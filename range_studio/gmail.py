"""Submit a new Range Studio export to the configured owner's own Gmail inbox."""
import ctypes
from ctypes import wintypes
import os
import smtplib
import ssl

ACCOUNT = 'owner@example.invalid'
TARGET = 'RangeStudio.Gmail'
MAX_VIDEO_BYTES = 25_000_000


class _Credential(ctypes.Structure):
    # Windows CREDENTIALW layout. Read only the named generic credential.
    _fields_ = [
        ('Flags', wintypes.DWORD), ('Type', wintypes.DWORD),
        ('TargetName', wintypes.LPWSTR), ('Comment', wintypes.LPWSTR),
        ('LastWritten', wintypes.FILETIME), ('CredentialBlobSize', wintypes.DWORD),
        ('CredentialBlob', ctypes.c_void_p), ('Persist', wintypes.DWORD),
        ('AttributeCount', wintypes.DWORD), ('Attributes', ctypes.c_void_p),
        ('TargetAlias', wintypes.LPWSTR), ('UserName', wintypes.LPWSTR),
    ]


def app_password():
    if os.name != 'nt':
        return None
    api = ctypes.windll.advapi32
    entry = ctypes.POINTER(_Credential)()
    if not api.CredReadW(TARGET, 1, 0, ctypes.byref(entry)):
        return None
    try:
        cred = entry.contents
        if cred.UserName != ACCOUNT or not cred.CredentialBlob:
            return None
        raw = ctypes.string_at(cred.CredentialBlob, cred.CredentialBlobSize)
        password = raw.decode('utf-16-le').rstrip('\0').replace(' ', '')
        if len(password) == 16 and password.isascii() and password.isalnum():
            return password
    except UnicodeError:
        return None
    finally:
        api.CredFree(entry)


def submit(draft):
    """One attempt. After DATA, a lost response does not imply non-delivery."""
    if draft is None:
        return 'Not sent. The email copy exceeds 25 MB. Export a single shot.'
    password = app_password()
    if not password:
        return 'Not sent. Check your Gmail setup in Windows Credential Manager.'
    headers = f'From: {ACCOUNT}\r\nTo: {ACCOUNT}\r\n'.encode('ascii')
    message = headers + draft.removeprefix(b'X-Unsent: 1\r\n')
    try:
        client = smtplib.SMTP_SSL('smtp.gmail.com', 465, timeout=30,
                                  context=ssl.create_default_context())
    except OSError:
        return 'Not sent. Could not connect to Gmail.'
    try:
        client.login(ACCOUNT, password)
        client.sendmail(ACCOUNT, [ACCOUNT], message)
        return f'Gmail accepted the replay for {ACCOUNT}.'
    except smtplib.SMTPAuthenticationError:
        return 'Not sent. Check the Google app password in Windows Credential Manager.'
    except (smtplib.SMTPRecipientsRefused, smtplib.SMTPResponseException):
        return 'Not sent. Gmail rejected the message. Check the attachment size and account.'
    except OSError:
        return 'Delivery unconfirmed. Check Gmail Sent before trying again.'
    finally:
        client.close()
