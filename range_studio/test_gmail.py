"""Offline coverage of both Email export screens. No network or real credentials."""
import ctypes
import gc
from email.parser import BytesParser
from email.policy import default
import os
from pathlib import Path
import smtplib
import ssl
import tempfile
import time
import tkinter as tk
import unittest
from unittest.mock import patch

from range_studio import gmail
from range_studio.flight import sample_session
from range_studio.media import DraftDialog, open_movie
from range_studio.studio import Studio
from range_studio.test_draft import lossless_fixture


class GmailTests(unittest.TestCase):
    def setUp(self):
        # Release prior test windows on Tk's thread before starting another worker.
        gc.collect()
        self.smtp = self.enterContext(patch('smtplib.SMTP_SSL'))
        self.client = self.smtp.return_value
        self.password = self.enterContext(patch.object(gmail, 'app_password', return_value='test-only'))
        self.root = tk.Tk()
        self.addCleanup(self.root.destroy)
        self.root.update()
        self.video = Path(self.enterContext(tempfile.TemporaryDirectory())) / 'André · Driver.mp4'
        self.original = lossless_fixture(self.video)
        self.draft = self.video.with_suffix('.eml')
        self.choose = self.enterContext(patch('tkinter.filedialog.asksaveasfilename',
                                              return_value=str(self.draft)))

    def wait_until(self, finished):
        limit = time.monotonic() + 10
        while not finished() and time.monotonic() < limit:
            self.root.update()
            time.sleep(.01)
        self.assertTrue(finished())

    def check_export(self, dialog):
        self.assertIn('owner@example.invalid', dialog.note['text'])
        self.choose.return_value = ''
        dialog.action.invoke()
        self.assertFalse(dialog.busy)
        self.smtp.assert_not_called()
        self.choose.return_value = str(self.draft)
        dialog.action.invoke()
        dialog.save()
        self.wait_until(lambda: not dialog.busy)
        dialog.save()
        self.assertIn('Gmail accepted', dialog.note['text'])
        self.smtp.assert_called_once()
        self.assertEqual(self.smtp.call_args.args, ('smtp.gmail.com', 465))
        tls = self.smtp.call_args.kwargs['context']
        self.assertTrue(tls.check_hostname)
        self.assertEqual(tls.verify_mode, ssl.CERT_REQUIRED)
        self.client.login.assert_called_once_with('owner@example.invalid', 'test-only')
        self.client.sendmail.assert_called_once()
        self.client.close.assert_called_once()
        sender, recipients, raw = self.client.sendmail.call_args.args
        self.assertEqual((sender, recipients), ('owner@example.invalid', ['owner@example.invalid']))
        msg = BytesParser(policy=default).parsebytes(raw)
        self.assertEqual(msg.get_all('To'), ['owner@example.invalid'])
        self.assertEqual(msg.get_all('From'), ['owner@example.invalid'])
        self.assertFalse(any(k in msg for k in ('Cc', 'Bcc', 'X-Unsent')))
        self.assertEqual(msg['Subject'], f'Range Studio replay – {self.video.stem}')
        self.assertEqual(msg.get_body().get_content().splitlines(), [
            'Here is my golf replay from Range Studio.', '',
            'This MP4 is optimized for email preview. The original video is unchanged.'])
        attachment, = msg.iter_attachments()
        self.assertEqual(attachment.get_filename(), f'{self.video.stem}-preview.mp4')
        self.assertEqual(attachment.get_content_type(), 'video/mp4')
        self.assertEqual(self.video.read_bytes(), self.original)
        self.assertLess(len(attachment.get_payload(decode=True)), len(self.original))
        self.assertEqual(raw.split(b'\r\n\r\n', 1)[1], self.draft.read_bytes().split(b'\r\n\r\n', 1)[1])
        dialog.close()

    def test_each_screen_only_after_explicit_completed_save(self):
        studio = Studio(self.root, [sample_session()])
        studio.update()
        export = studio.show_export()
        self.choose.return_value = str(self.video)
        with patch('range_studio.media.Export.encode'):
            export.save()
            self.wait_until(lambda: export.job is None)
        self.smtp.assert_not_called()
        self.check_export(export.email_export())
        self.smtp.reset_mock()
        with patch('tkinter.filedialog.askopenfilename', return_value=str(self.video)), \
             patch('range_studio.media.decode'):
            player = open_movie(studio)
            self.smtp.assert_not_called()
            self.check_export(player.email_export())
            self.assertTrue(player.paused)

    def test_failed_save_preserves_previous_draft_and_never_connects(self):
        self.draft.write_bytes(b'old')
        dialog = DraftDialog(self.root, self.video)
        self.choose.side_effect = tk.TclError
        dialog.save()
        self.assertFalse(dialog.busy)
        self.assertIn('Nothing sent', dialog.note['text'])
        self.choose.side_effect = None
        with patch('range_studio.draft.os.replace', side_effect=PermissionError):
            dialog.save()
            self.wait_until(lambda: not dialog.busy)
        self.assertIn('Could not save', dialog.note['text'])
        self.assertEqual(self.draft.read_bytes(), b'old')
        for bad in (b'', b'invalid video'):
            self.video.write_bytes(bad)
            dialog.save()
            self.wait_until(lambda: not dialog.busy)
            self.assertEqual(self.draft.read_bytes(), b'old')
            self.assertEqual(self.video.read_bytes(), bad)
        self.smtp.assert_not_called()

    def test_original_above_limit_preview_below_limit_sends_once(self):
        with patch.object(gmail, 'MAX_VIDEO_BYTES', len(self.original)-1):
            self.check_export(DraftDialog(self.root, self.video))

    def test_size_limit_and_removed_credential_keep_draft_offline(self):
        with patch.object(gmail, 'MAX_VIDEO_BYTES', 100):
            dialog = DraftDialog(self.root, self.video)
            dialog.save()
            self.wait_until(lambda: not dialog.busy)
            self.assertIn('Not sent. The email copy exceeds', dialog.note['text'])
            self.assertTrue(self.draft.exists())
            dialog.close()
        dialog = DraftDialog(self.root, self.video)
        self.password.return_value = None
        dialog.save()
        self.wait_until(lambda: not dialog.busy)
        self.assertIn('Not sent', dialog.note['text'])
        self.smtp.assert_not_called()

    def test_auth_error_never_submits_or_displays_server_text(self):
        self.client.login.side_effect = smtplib.SMTPAuthenticationError(535, b'sensitive')
        dialog = DraftDialog(self.root, self.video)
        dialog.save()
        self.wait_until(lambda: not dialog.busy)
        self.assertIn('Not sent', dialog.note['text'])
        self.assertNotIn('sensitive', dialog.note['text'])
        self.client.sendmail.assert_not_called()
        self.client.close.assert_called_once()
        self.assertTrue(self.draft.exists())

    def test_lost_response_does_not_retry_or_report_success(self):
        self.client.sendmail.side_effect = TimeoutError
        dialog = DraftDialog(self.root, self.video)
        dialog.save()
        self.wait_until(lambda: not dialog.busy)
        dialog.save()
        self.assertIn('Delivery unconfirmed', dialog.note['text'])
        self.client.sendmail.assert_called_once()
        self.assertTrue(self.draft.exists())


@unittest.skipUnless(os.name == 'nt', 'Windows Credential Manager')
class CredentialTests(unittest.TestCase):
    def test_only_specific_generic_credential_with_exact_account(self):
        blob = ctypes.create_unicode_buffer('abcd efgh ijkl mnop')
        entry = gmail._Credential(UserName='owner@example.invalid', CredentialBlob=ctypes.addressof(blob),
                                  CredentialBlobSize=ctypes.sizeof(blob)-2)

        def read(target, kind, flags, output):
            self.assertEqual((target, kind, flags), ('RangeStudio.Gmail', 1, 0))
            ctypes.cast(output, ctypes.POINTER(ctypes.POINTER(gmail._Credential)))[0] = ctypes.pointer(entry)
            return True

        with patch.object(ctypes.windll, 'advapi32') as api:
            api.CredReadW.side_effect = read
            self.assertEqual(gmail.app_password(), 'abcdefghijklmnop')
            entry.UserName = 'someone@example.org'
            self.assertIsNone(gmail.app_password())
            self.assertEqual(api.CredFree.call_count, 2)
            api.CredReadW.side_effect = None
            api.CredReadW.return_value = False
            self.assertIsNone(gmail.app_password())
