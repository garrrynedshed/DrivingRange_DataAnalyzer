"""Verify the actual MIME payload and the unsent draft workflow, without a mail app."""
from email.parser import BytesParser
from email.policy import default
import gc
from pathlib import Path
import random
import subprocess
import tempfile
import time
import tkinter as tk
import unittest
from unittest.mock import patch

import imageio_ffmpeg
from range_studio.draft import make_draft
from range_studio.media import DraftDialog
from range_studio.video import NO_WINDOW
from replay_video import find_encoder


def lossless_fixture(path):
    # Enough detail to exercise multiple MIME chunks even after email compression.
    rgb = random.Random(42).randbytes(320 * 180 * 3 * 6)
    subprocess.run([find_encoder(), '-nostdin', '-loglevel', 'error', '-f', 'rawvideo',
                    '-pix_fmt', 'rgb24', '-s', '320x180', '-r', '30', '-i', 'pipe:0',
                    '-c:v', 'libx264rgb', '-crf', '0', str(path)],
                   input=rgb, check=True, creationflags=NO_WINDOW)
    return path.read_bytes()


class DraftTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.video = Path(folder.name) / '7 Iron · André.mp4'
        self.original = lossless_fixture(self.video)
        self.draft = self.video.with_suffix('.eml')

    def verify(self):
        raw = self.draft.read_bytes()
        self.assertNotIn(b'\n', raw.replace(b'\r\n', b''))
        msg = BytesParser(policy=default).parsebytes(raw)
        self.assertFalse(msg.defects)
        self.assertEqual(msg['X-Unsent'], '1')
        self.assertIn(self.video.stem, msg['Subject'])
        self.assertFalse(any(name in msg for name in ['To','Cc','Bcc','From']))
        attachment, = msg.iter_attachments()
        self.assertEqual(attachment.get_content_type(), 'video/mp4')
        self.assertEqual(attachment.get_filename(), f'{self.video.stem}-preview.mp4')
        self.assertEqual(self.video.read_bytes(), self.original)
        self.assertEqual(set(self.video.parent.iterdir()), {self.video, self.draft})
        preview = self.video.parent / attachment.get_filename()
        data = attachment.get_payload(decode=True)
        self.assertGreater(len(data), 57*2048)
        self.assertLess(len(data), len(self.original))
        preview.write_bytes(data)
        reader = imageio_ffmpeg.read_frames(str(preview))
        meta = next(reader)
        self.assertEqual(meta['codec'], 'h264')
        self.assertIn('yuv420p', meta['pix_fmt'])
        self.assertIn('bt709', meta['pix_fmt'])
        self.assertEqual((meta['size'], meta['fps']), ((320, 180), 30))
        self.assertEqual(sum(1 for frame in reader), 6)

    def test_multi_chunk_attachment_and_unicode(self):
        make_draft(self.video, self.draft)
        self.verify()

    def test_error_keeps_previous_draft(self):
        self.draft.write_bytes(b'old draft')
        with patch('range_studio.draft.os.replace', side_effect=PermissionError):
            with self.assertRaises(PermissionError):
                make_draft(self.video, self.draft)
        self.assertEqual(self.draft.read_bytes(), b'old draft')
        self.assertFalse(list(self.draft.parent.glob('*.part')))

    def test_unsafe_target_and_missing_video(self):
        with self.assertRaises(ValueError):
            make_draft(self.video, self.video)
        with self.assertRaises(FileNotFoundError):
            make_draft(self.video.with_name('missing.mp4'), self.draft)
        self.assertFalse(self.draft.exists())

    def test_invalid_video_preserves_input_and_draft(self):
        self.video.write_bytes(b'broken mp4')
        self.draft.write_bytes(b'old draft')
        with self.assertRaisesRegex(ValueError, 'email copy'):
            make_draft(self.video, self.draft)
        self.assertEqual(self.draft.read_bytes(), b'old draft')
        self.assertEqual(self.video.read_bytes(), b'broken mp4')

    @patch('range_studio.gmail.app_password', return_value=None)
    @patch('range_studio.gmail.smtplib.SMTP_SSL')
    def test_cancel_save_and_open_only_on_request(self, smtp, password):
        gc.collect()
        root = tk.Tk()
        self.addCleanup(root.destroy)
        root.update()
        dialog = DraftDialog(root, self.video)
        root.update()
        with patch('range_studio.media.os.startfile', create=True) as launch, \
             patch('range_studio.media.filedialog.asksaveasfilename', side_effect=['',str(self.draft)]):
            dialog.action.invoke()
            self.assertFalse(self.draft.exists())
            dialog.action.invoke()
            end = time.monotonic() + 8
            while dialog.busy and time.monotonic() < end:
                root.update()
                time.sleep(.01)
            self.assertFalse(dialog.busy)
            self.verify()
            launch.assert_not_called()
            self.assertEqual(dialog.action.cget('text'), 'Open draft')
            dialog.action.invoke()
            launch.assert_called_once_with(self.draft)
            smtp.assert_not_called()
