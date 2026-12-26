# Signal watch

Saves the public posts of the Telegram channels in `channels.txt`, so a post that is edited or deleted later is not lost.
It reads the public page `t.me/s/<channel>`. There is no login, no password and no key here. Never add one.

- Add or remove a channel: change `channels.txt`, one name per line.
- Run it now: **Actions**, **Save new posts**, **Run workflow**.
- `posts/status.json` shows when it last ran and which channels could be read.
