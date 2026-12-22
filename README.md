# Autoposter

**English** · [Русский](README.ru.md)

Autoposter keeps a queue of your posts for Threads and a Telegram channel and publishes only what you have approved. After every batch
it collects the statistics, finds the posts that did
better than usual, and hands your AI model a short brief so it can propose the next batch.

You stay the editor: the model writes drafts, you decide what goes out.

## How it works

1. **Your account first.** On the first run the model reads the posts you have already published and their
   statistics: what you write about, how, and what did better than your median. From that it proposes your
   account profile, writing rules and first hypotheses; you correct them. A new account starts from your answers.
2. **Drafts.** Your AI model writes posts into the `posts/` folder as plain Markdown files, using your account
   profile, your writing rules and your hypotheses about what works. Every new draft is unapproved.
3. **Approval.** You read the batch, fix what you want, and mark the posts that may go out.
4. **Publishing.** On schedule, Autoposter publishes the approved posts —
   threads, carousels, images, video and a follow-up comment included.
5. **Statistics.** It downloads the numbers and finds the posts that beat the
   account's median.
6. **Next batch.** It writes a brief for the model: what took off, what did not, which hypotheses it supports.
   The model proposes new drafts, and the loop starts again from step 2.

Optionally, Autoposter answers comments that contain a keyword under your recent posts with a reply you approved
beforehand — for a «comment the word and get the link» post (Threads cannot send direct messages through its API).

This release publishes to Threads (one or several accounts) and to a public Telegram channel through your own bot.

## Your language

Autoposter itself speaks English. Your posts, profile, rules and the model's drafts are in whatever language you
choose — one or several: set `content_language` in `autoposter.yaml` (for example `[en, es]`), and the model writes
each draft in one of them. Statistics are split by language, so you see which one works better. Your AI assistant
talks to you in your own language during setup.

## Statistics your way

Autoposter downloads the numbers from each network and keeps them as plain Markdown in `statistics/`: a table of
your posts that did better than usual and a note for each of them. Ask your AI assistant to show the statistics the
way you like — a short summary, a table, a chart, a comparison of languages or hours. By default it writes a
Markdown report you can open in any editor.

## Safe by default

- Nothing is sent until you turn sending on for the whole storage folder.
- A post is published only after you approve it.
- A post whose outcome is unknown — the network may have published it, but no answer came back — is never retried
  blindly. You check the network and tell Autoposter what happened.
- Risky options are off and each is turned on by a separate line, with a warning: publishing without approval,
  posting more often than the safety interval, a link in every post, automatic token renewal in GitHub Actions.
- Your keys stay on your computer or in your GitHub repository's secrets. Never paste them into a chat.

## Set it up with your AI assistant

Autoposter is made for **Claude Code or Codex** — an assistant that works with files and runs commands on your
computer: it writes drafts into your storage folder and reads the statistics there. A chat-only assistant cannot do
that. Open Claude Code or Codex next to this repository and write:

```text
Read AI-SETUP.md and help me set up Autoposter. Go one step at a time and wait for my answer.
Do not ask me to paste tokens into the chat, and do not publish anything without my explicit approval.
```

It will check your computer, create your storage folder, connect Threads or your Telegram channel, read your published posts, fill in your
profile from them and walk you through the first batch — without sending anything until you say so.

## What you need

- Claude Code or Codex;
- Python 3.10 or newer and Git (or download this repository as a ZIP from GitHub);
- a Mac or Windows 10/11 for the setup and the drafts; posts can go out from GitHub Actions while it is off;
- a Threads account, a public Telegram channel, or both.

## Install by hand

### Mac

```bash
git clone https://github.com/cookiespooky/autoposter.git ~/autoposter
python3 -m venv ~/.autoposter-venv
~/.autoposter-venv/bin/python -m pip install ~/autoposter
mkdir -p ~/my-posts
cp -R ~/autoposter/template/. ~/my-posts/
cd ~/my-posts
~/.autoposter-venv/bin/autoposter post run --dry-run
```

### Windows (PowerShell)

```powershell
git clone https://github.com/cookiespooky/autoposter.git $HOME\autoposter
py -3 -m venv $HOME\autoposter-venv
& $HOME\autoposter-venv\Scripts\python -m pip install $HOME\autoposter
Copy-Item $HOME\autoposter\template $HOME\my-posts -Recurse
Set-Location $HOME\my-posts
& $HOME\autoposter-venv\Scripts\autoposter.exe post run --dry-run
```

The dry run shows the queue and sends nothing: the example post is not approved and sending is off.

### Update

```bash
git -C ~/autoposter pull
~/.autoposter-venv/bin/python -m pip install ~/autoposter
```

On Windows: `git -C $HOME\autoposter pull`, then the same `pip install` line as in the install. Your storage folder
is not touched.

## A post

```markdown
---
publish: 2030-01-15 10:00
approved: no
networks: [threads]
language: en
---

The text of the post.
```

Change `approved: no` to `yes` when the post may go out. Sending as a whole is turned on by `post_send: yes` in
`autoposter.yaml`.

## Images and video

Threads does not take a file from your computer: it downloads every image and video from a public address. So a post
with media needs a place on the internet that Meta's servers can reach — your own site or server, or a file hosting
that gives a direct link to the file. Put the link into the post as `![](https://example.com/video.mp4)`, or set
`post_media_dir` and `post_media_url` in `autoposter.yaml` and embed local files. Text-only posts need none of this.

`autoposter post check` opens the address from your computer only. If Threads then rejects the post with
`ERROR UNKNOWN`, Meta could not download the file. A host in a country where Meta is blocked does not work, and
neither does a file in a private repository — including the storage repository used with GitHub Actions.

## Telegram channel

A bot you create in [@BotFather](https://t.me/BotFather) publishes to the channel; make it an administrator of the
channel with the right to post. Set `telegram_channel` in `autoposter.yaml` to the channel's public name without
`@`, and put the bot's key into `.autoposter/keys/telegram-post-token`. Statistics (views) are read from the channel's
public page, so the channel must be public.

A Telegram post is one message: up to 4096 characters, or a picture from `image:` with a caption up to 1024. The picture
may be a local file, no public hosting needed. Inline images and video are for Threads only, so a post with them
goes to Telegram as a separate note.

## Where it runs

Pick one:

- **your Mac** — a background job that checks the queue every few minutes;
- **your Windows PC** — a Task Scheduler task;
- **GitHub Actions** — your own private copy of this repository becomes your storage folder, and GitHub publishes
  on schedule even when your computer is off. Keys go into the repository's secrets. Threads token renewal is
  your choice: a reminder 10 days before expiry, or automatic renewal.

Threads is not reachable from some countries; run them from where Meta works, or from GitHub
Actions.

## More

- [AI-SETUP.md](AI-SETUP.md) — the step-by-step guide your AI assistant follows;
- [docs/technical.md](docs/technical.md) — commands, settings, file formats, schedulers and development;
- [Life OS](https://lifeos.antonlozhkin.ru/en/) — a notes vault your model can find its way in; Autoposter plugs into it,
  so drafts can grow from your own notes and ideas. Separate and optional.

## License

[MIT](LICENSE)
