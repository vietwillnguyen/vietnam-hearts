"""A rejected Gmail login must be reported as a rejected login.

Gmail closes the connection right after it answers a failed ``AUTH`` with
``535 5.7.8 Username and Password not accepted``. ``smtplib.SMTP.login`` does
not stop at that answer: it goes on to try the next mechanism the server
advertised, over a socket that is already closed, and that second attempt's
``SMTPServerDisconnected("Connection unexpectedly closed")`` is what escapes.
Volunteer sync logged exactly that, so a revoked app password read as a
network fault.

These tests drive the real ``smtplib`` client against a local server that
answers the way Gmail does, because a stub standing in for ``smtplib.SMTP``
would skip the very code that hid the 535.
"""

from __future__ import annotations

import smtplib
import socket
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from unittest.mock import patch

import pytest

from app.services.email_service import EmailService
from tests.fixtures.logs import attached_caplog

GMAIL_535 = (
    b"535-5.7.8 Username and Password not accepted. For more information, go to\r\n"
    b"535 5.7.8  https://support.google.com/mail/?p=BadCredentials - gsmtp\r\n"
)


class GmailLikeServer:
    """One-connection-at-a-time SMTP server that answers AUTH like Gmail.

    ``accept_login`` decides whether the first AUTH gets 235 or Gmail's 535,
    after which the server hangs up as Gmail does. Every AUTH verb it is sent
    is recorded, so a test can see how many attempts the client made.
    """

    def __init__(self, accept_login: bool):
        self.accept_login = accept_login
        self.auth_commands: list[str] = []
        self.messages_received = 0
        self._listener = socket.create_server(("127.0.0.1", 0))
        self._listener.settimeout(5)
        self.port = self._listener.getsockname()[1]
        self._thread = threading.Thread(target=self._serve, daemon=True)

    def _serve(self) -> None:
        while True:
            try:
                conn, _ = self._listener.accept()
            except OSError:
                return
            with conn:
                conn.settimeout(5)
                self._session(conn.makefile("rb"), conn)

    def _session(self, reader, conn: socket.socket) -> None:
        conn.sendall(b"220 smtp.test ESMTP ready\r\n")
        in_data = False
        for raw in reader:
            line = raw.decode("ascii", "replace").rstrip("\r\n")
            if in_data:
                if line == ".":
                    in_data = False
                    self.messages_received += 1
                    conn.sendall(b"250 2.0.0 OK queued\r\n")
                continue
            verb = line.split(" ", 1)[0].upper()
            if verb == "EHLO":
                conn.sendall(
                    b"250-smtp.test at your service\r\n"
                    b"250-SIZE 35882577\r\n"
                    b"250-AUTH LOGIN PLAIN XOAUTH2\r\n"
                    b"250 8BITMIME\r\n"
                )
            elif verb == "AUTH":
                self.auth_commands.append(line.split(" ", 2)[1].upper())
                if self.accept_login:
                    conn.sendall(b"235 2.7.0 Accepted\r\n")
                else:
                    conn.sendall(GMAIL_535)
                    return  # Gmail hangs up after a rejected login.
            elif verb in ("MAIL", "RCPT"):
                conn.sendall(b"250 2.1.0 OK\r\n")
            elif verb == "DATA":
                in_data = True
                conn.sendall(b"354 Go ahead\r\n")
            elif verb in ("QUIT", "RSET", "NOOP"):
                conn.sendall(b"221 2.0.0 closing connection\r\n")
                if verb == "QUIT":
                    return
            else:
                conn.sendall(b"502 5.5.1 Unrecognized command\r\n")

    def __enter__(self) -> GmailLikeServer:
        self._thread.start()
        return self

    def __exit__(self, *exc) -> None:
        self._listener.close()
        self._thread.join(timeout=5)


class _SMTPWithoutTLS(smtplib.SMTP):
    """The real client, minus the TLS upgrade a plain local socket cannot do.

    Everything after STARTTLS - mechanism choice, AUTH and the reply handling
    that hid the 535 - is the stock smtplib code.
    """

    def starttls(self, *args, **kwargs):
        return (220, b"2.0.0 Ready to start TLS")


@contextmanager
def gmail_like(accept_login: bool) -> Iterator[tuple[EmailService, GmailLikeServer]]:
    with GmailLikeServer(accept_login) as server:
        service = EmailService()
        service.smtp_server = "127.0.0.1"
        service.smtp_port = server.port
        service.email_sender = "sender@example.org"
        service.smtp_username = "sender@example.org"
        service.smtp_password = "not-the-real-app-password"
        with patch("app.services.email_service.smtplib.SMTP", _SMTPWithoutTLS):
            yield service, server


class TestRejectedLogin:
    def test_surfaces_gmails_535_instead_of_a_closed_connection(self):
        with gmail_like(accept_login=False) as (service, server):
            with pytest.raises(smtplib.SMTPAuthenticationError) as raised:
                service._open_smtp_session()

        assert raised.value.smtp_code == 535
        assert b"Username and Password not accepted" in raised.value.smtp_error
        assert server.auth_commands == ["PLAIN"], (
            "a second AUTH after Gmail's 535 only meets the closed socket and "
            "replaces the 535 with 'Connection unexpectedly closed'"
        )

    def test_confirmation_email_logs_the_rejection_and_where_it_happened(
        self, test_db, mock_volunteer, caplog
    ):
        with (
            gmail_like(accept_login=False) as (service, _),
            patch("app.services.email_service.config.get_dry_run", return_value=False),
            attached_caplog(caplog, "api"),
        ):
            sent = service.send_confirmation_email(test_db, mock_volunteer)

        assert sent is False
        assert "Connection unexpectedly closed" not in caplog.text
        assert "Username and Password not accepted" in caplog.text
        # Host, port, TLS mode and stage, so the next reader can tell a
        # credential from a network fault without reproducing it.
        assert "127.0.0.1" in caplog.text
        assert "STARTTLS" in caplog.text
        assert "login" in caplog.text
        assert "not-the-real-app-password" not in caplog.text


class TestAcceptedLogin:
    def test_confirmation_email_still_sends(self, test_db, mock_volunteer):
        with (
            gmail_like(accept_login=True) as (service, server),
            patch("app.services.email_service.config.get_dry_run", return_value=False),
        ):
            sent = service.send_confirmation_email(test_db, mock_volunteer)

        assert sent is True
        assert server.auth_commands == ["PLAIN"]
        assert server.messages_received == 1

    def test_custom_email_still_sends(self):
        with gmail_like(accept_login=True) as (service, server):
            sent = service.send_custom_email(
                "someone@example.com", "Subject", "<p>Hi</p>"
            )

        assert sent is True
        assert server.messages_received == 1
