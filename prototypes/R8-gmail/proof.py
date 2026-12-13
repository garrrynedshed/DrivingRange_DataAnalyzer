"""From the project root, run py -m prototypes.R8-gmail.proof. No network calls."""
from email import policy
from email.parser import BytesParser
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory

from range_studio.draft import make_draft

video = Path('build-evidence/R6/Recorded-shot.mp4')
approved = Path('build-evidence/R8/Recorded-shot-preview.mp4')
original_hash = sha256(video.read_bytes()).hexdigest()
account = 'owner@example.invalid'
outbox = []
with TemporaryDirectory() as folder:
    target = Path(folder) / 'sample.eml'
    for event in ('open', 'save video', 'cancel', 'error', 'complete', 'complete'):
        if event != 'complete' or outbox:
            continue
        raw = make_draft(video, target).read_bytes()
        assert raw.startswith(b'X-Unsent: 1\r\n')
        headers = f'From: {account}\r\nTo: {account}\r\n'.encode()
        outbox.append(headers + raw.removeprefix(b'X-Unsent: 1\r\n'))
    payload, = outbox
    message = BytesParser(policy=policy.default).parsebytes(payload)
    assert message.get_all('To') == [account] and message['From'] == account
    assert not any(key in message for key in ('Cc', 'Bcc', 'X-Unsent'))
    attachment, = message.iter_attachments()
    data = attachment.get_payload(decode=True)
    assert attachment.get_filename() == approved.name
    assert data == approved.read_bytes()
    assert original_hash == sha256(video.read_bytes()).hexdigest()
    print(f'Offline feasibility only. One captured message to {account}.')
    print(attachment.get_filename(), len(data), 'bytes identical to approved Gmail sample. SHA256', sha256(data).hexdigest())
    print('Original unchanged.', original_hash)
    print('No Gmail connection or live email.')
