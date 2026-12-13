"""Save the local draft before optionally submitting the same replay through Gmail."""
from email.message import EmailMessage
from email.policy import SMTP
from pathlib import Path
import base64
import os
import tempfile

from range_studio import gmail
from range_studio.video import email_copy


def make_draft(video, destination):
    return _save_draft(video, destination, False)[0]


def _save_draft(video, destination, capture):
    source = Path(video)
    target = Path(destination)
    if source.suffix.lower() != '.mp4' or target.suffix.lower() != '.eml':
        raise ValueError('Choose an MP4 video and a draft file ending in .eml.')
    if target.exists() and source.samefile(target):
        raise ValueError('Save the draft separately from the video.')
    if not source.stat().st_size:
        raise ValueError('The video is empty.')
    with tempfile.TemporaryDirectory() as folder:
        preview = Path(folder) / 'preview.mp4'
        email_copy(source, preview)
        return _attach(preview, source.stem, target, capture)


def _attach(preview, title, target, capture):
    msg = EmailMessage(policy=SMTP)
    msg['X-Unsent'] = '1'
    msg['Subject'] = f'Range Studio replay – {title}'
    msg.set_content('Here is my golf replay from Range Studio.\n\n'
                    'This MP4 is optimized for email preview. The original video is unchanged.')
    msg.add_attachment(b'', maintype='video', subtype='mp4', filename=f'{title}-preview.mp4', cte='base64')
    # Stream the attachment in complete 76-character MIME lines. Long sessions can
    # exceed the memory available to build a second copy of the video.
    template = msg.as_bytes()
    end = b'--' + msg.get_boundary().encode('ascii') + b'--'
    head, tail = template.rsplit(end, 1)
    snapshot = None
    with preview.open('rb') as video_file:
        part = tempfile.NamedTemporaryFile(dir=target.parent, delete=False, suffix='.part')
        temp = Path(part.name)
        try:
            with part as output:
                output.write(head.rstrip(b'\r\n') + b'\r\n\r\n')
                while chunk := video_file.read(57*2048):
                    output.write(base64.encodebytes(chunk).replace(b'\n', b'\r\n'))
                output.write(end + tail)
                if not video_file.tell():
                    raise ValueError('The video is empty.')
                if capture and video_file.tell() <= gmail.MAX_VIDEO_BYTES:
                    # Never send a file reopened from a user-writable path after publication.
                    output.seek(0)
                    snapshot = output.read()
            os.replace(temp, target)
        finally:
            temp.unlink(missing_ok=True)
    return target, snapshot


def write_draft(video, destination, results, send=False):
    try:
        path, snapshot = _save_draft(video, destination, send)
    except Exception as exc:
        results.put(exc)
        return
    status = 'Nothing sent. Open the draft to add recipients in your mail app.'
    if send:
        try:
            status = gmail.submit(snapshot)
        except Exception:
            # Keep the saved draft and avoid exposing server replies or retrying a send.
            status = 'Delivery unconfirmed. Check Gmail Sent before trying again.'
    results.put((path, status))
