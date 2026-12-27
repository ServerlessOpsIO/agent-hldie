'''The call the Slack receiving service makes to the agent.

The agent is the AgentCore runtime in this stack. It is called with the
caller's IAM role; see docs/handbook/04-architecture.md for its interface.

Nothing in this module logs. It handles prompts and replies.
'''

import json
import os
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

import boto3
from botocore.config import Config

# One attempt may take this long. The SDK's own retries are off: the worker
# decides when to try again.
ATTEMPT_SECONDS = 100
CONNECT_SECONDS = 5

KIND_ANSWER = 'answer'
KIND_INPUT_REJECTION = 'input_rejection'
# The agent judged that the message needed nothing from it. Nothing is posted.
KIND_NO_REPLY = 'no_reply'
# The agent kept, or refused to keep, Slack's confirmation of a delivered set of files.
KIND_DELIVERY_RECORDED = 'delivery_recorded'

CHANNEL_THREAD = 'channel_thread'
DIRECT_MESSAGE = 'direct_message'

_client: Optional[Any] = None


class AgentFailed(Exception):
    '''The agent did not answer, or its answer could not be read.'''


@dataclass
class AgentReply:
    '''What the agent returned.'''
    kind: str
    text: str
    request_id: Optional[str]
    # Documents to deliver as files: each has a filename, a title and its Markdown.
    documents: List[Dict[str, str]] = field(default_factory=list)
    # For a frozen set of files among the documents: which set it is, and the digest
    # of each file, so the worker can confirm that Slack holds every one unchanged.
    delivery: Optional[Dict[str, Any]] = None


def client() -> Any:
    global _client
    if _client is None:
        _client = boto3.client(
            'bedrock-agentcore',
            config=Config(
                read_timeout=ATTEMPT_SECONDS,
                connect_timeout=CONNECT_SECONDS,
                retries={'total_max_attempts': 1},
            ),
        )
    return _client


def _documents(body: Dict[str, Any]) -> List[Dict[str, str]]:
    '''Return the documents in a reply, keeping only those that are whole.'''
    documents = body.get('documents')
    if not isinstance(documents, list):
        return []
    return [
        {key: document[key] for key in ('filename', 'title', 'markdown')}
        for document in documents
        if isinstance(document, dict)
        and all(isinstance(document.get(key), str) and document[key]
                for key in ('filename', 'title', 'markdown'))
    ]


def _delivery(body: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    '''Return the frozen set a reply says it carries, or None when it carries none or it is malformed.'''
    delivery = body.get('delivery')
    if not isinstance(delivery, dict):
        return None
    if not all(isinstance(delivery.get(key), str) and delivery[key]
               for key in ('sessionId', 'revisionId', 'setDigest')):
        return None
    files = delivery.get('files')
    if not isinstance(files, list) or not files or not all(
            isinstance(f, dict) and isinstance(f.get('filename'), str) and isinstance(f.get('digest'), str)
            for f in files):
        return None
    return {
        'sessionId': delivery['sessionId'], 'revisionId': delivery['revisionId'],
        'setDigest': delivery['setDigest'],
        'files': [{'filename': f['filename'], 'digest': f['digest']} for f in files],
    }


def _invoke(session_id: str, fields: Dict[str, Any]) -> Any:
    payload = json.dumps({key: value for key, value in fields.items() if value is not None})
    response = client().invoke_agent_runtime(
        agentRuntimeArn=os.environ['AGENT_RUNTIME_ARN'],
        runtimeSessionId=session_id,
        payload=payload.encode('utf-8'),
        contentType='application/json',
        accept='application/json',
    )
    return response.get('statusCode'), json.loads(response['response'].read())


def record_delivery(session_id: str, delivery: Dict[str, str], event_ref: Dict[str, str]) -> bool:
    '''Tell the agent that Slack holds every file of one frozen set. Return whether it kept that.

    Sent only after every upload of the set succeeded with its bytes unchanged.
    The agent keeps the confirmation against that exact set, and nothing else
    it holds changes. Never raises: a confirmation that is not kept leaves the
    set undelivered as far as the agent knows, which is the safe side.
    '''
    try:
        status, body = _invoke(session_id, {'deliveryReceipt': {**delivery, 'eventRef': event_ref}})
    except Exception:
        return False
    return status in (None, 200) and isinstance(body, dict) and body.get('kind') == KIND_DELIVERY_RECORDED


def ask(
    session_id: str,
    prompt: str,
    slack_user_id: str,
    *,
    speaker_name: Optional[str] = None,
    conversation_type: Optional[str] = None,
    addressed: Optional[bool] = None,
    message_id: Optional[str] = None,
    thread_ends_at: Optional[str] = None,
) -> AgentReply:
    '''Ask the agent once and return its reply.

    speaker_name is the writer's name as Slack displays it. conversation_type
    and addressed let the agent decide whether it may stay quiet. message_id is
    the same on a second attempt at one message, so the agent records what the
    message leads to once. thread_ends_at is when a channel thread stops being
    answered. Any of them left as None is not sent.

    No actorId is sent. The agent keeps memory by session and by actor, so
    sending the person as the actor would give each person in a thread a
    conversation of their own. slackUserId is information for a later feature;
    the agent ignores it today.

    Raises AgentFailed for anything but an answer or an input rejection.
    '''
    fields = {
        'prompt': prompt,
        'slackUserId': slack_user_id,
        'speakerName': speaker_name,
        'conversationType': conversation_type,
        'addressed': addressed,
        'messageId': message_id,
        'threadEndsAt': thread_ends_at,
    }
    try:
        status, body = _invoke(session_id, fields)
    except Exception as error:
        # The error is not chained: it may quote the prompt.
        raise AgentFailed(type(error).__name__) from None

    request_id = body.get('requestId') if isinstance(body, dict) else None
    if status not in (None, 200) or not isinstance(body, dict):
        raise AgentFailed(f'status {status}')
    if body.get('kind') not in (KIND_ANSWER, KIND_INPUT_REJECTION, KIND_NO_REPLY):
        raise AgentFailed(str(body.get('kind')))
    text = (body.get('text') or '').strip()
    if body['kind'] == KIND_ANSWER and not text:
        raise AgentFailed('empty answer')
    documents = _documents(body) if body['kind'] == KIND_ANSWER else []
    delivery = _delivery(body) if documents else None
    return AgentReply(kind=body['kind'], text=text, request_id=request_id, documents=documents,
                      delivery=delivery)
