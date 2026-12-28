# Safety

- **Approvals are on by default.** Deleting, sending, installing and running commands ask first. The Auto button turns that off: use it only while you watch.
- **Text from websites, mails and files can try to give orders to an AI.** Do not let the assistant work on pages you do not trust while Auto is on.
- **Telegram:** only the chat you paired can talk to it. Scheduled tasks sent from there wait for your yes on the PC.
- **The control port** listens only on your own PC and needs the token in `config/control-token.txt`. Never share that file.
- **Keys** belong in the settings window or `config/secrets.env`. Never put them in an issue, a chat or a commit.

## Found a hole?

Please do not open a public issue. Use "Report a vulnerability" in the Security tab of the repository.
