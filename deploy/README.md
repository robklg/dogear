# Dogear

Kids get better at reading by doing it often and by thinking about what they read.
From the outside, both are hard to see: was it ten minutes or half an hour, and did
the story come across? Dogear is an app that goes along with the paper books
a child already reads. It makes each bit of reading count, and asks about the pages
that were really read.

<p>
<img src="screens/reading.png" width="31%" alt="The reading screen: the book, a timer at 18:24 and the advice to put the phone down.">
<img src="screens/question.png" width="31%" alt="A question about the story, answered right, with the sentence of the book that shows the answer.">
<img src="screens/score.png" width="31%" alt="The score: 66 dog-ears, for reading, a summary, the questions and looking for new words.">
</p>

- **Add a book** by its title, its ISBN or a photo of the cover.
- **Read.** Start the timer, put the phone down and read. Afterwards, take a photo of
  the pages: that is how the app knows what to ask about.
- **Think about it.** A few questions follow, and the app shows the sentence in the
  book that holds the answer. Each reader chooses what to get better at:
  understanding, new words or reading faster. The goal can add a short summary or
  an explanation of difficult words.
- **See it add up.** Reading earns dog-ears, which buy new colours for the app. A
  wrong answer never costs any. Streaks and graphs show the progress, also to a
  parent.

## Run your own

Dogear is made for one household: you run an instance for the readers and
parents in it. There are two ways to do that.

| | [One server](server/README.md) | [Kubernetes](kubernetes/README.md) |
| --- | --- | --- |
| Choose it when | you have a small server, a virtual machine or a computer at home | you already run a cluster |
| You need | Docker with Docker Compose | a cluster with an ingress controller and PostgreSQL |
| Images | built on your server | published by CI, for x86-64 |
| Updates | `git pull` and one command | a new commit in your manifests, by hand or by CI |

If you hesitate, take the server.

## What runs

![A phone or computer reaches the proxy over HTTPS. The proxy sends /api to the core server and everything else to the browser app. The core server uses PostgreSQL, the book catalogue and the assessment worker, and the worker uses the Claude API.](parts.svg)

- The **browser app** is a set of static files.
- The **core server** holds the accounts and all reading. Everything it stores is
  in PostgreSQL, so that is the one thing to back up.
- The **assessment worker** asks the language model. It checks no sign-in, so only
  the core server may reach it. Both setups see to that.

## Before you start

**An address with HTTPS.** Browsers open the camera only over HTTPS, and the
sign-in needs it too. A name that exists only on your home network works as well;
the server guide shows how.

**A key for the Claude API**, from the [Claude Console](https://platform.claude.com).
The app uses it to read photos of pages, to ask questions and to check summaries.
You pay Anthropic for what the app uses, so set a spend limit there. In
our measurements (`evals/results.md` in the code), reading a photo of a page costs about
$0.001 with the default model and $0.02 with the larger one. The questions and
the check of a summary add a few cents to a reading session.

You can look around without a key first. Set `DOGEAR_LLM_PROVIDER`,
`DOGEAR_RECOGNISER` and `DOGEAR_PAGE_READER` to `fixed`: the app then invents every
page and every judgement.

**A decision about who can reach it.** The app does not limit how often somebody
can guess a password. Keep an instance on your home network or behind a VPN if you
can. If it is on the internet, give every account a long password, also those of
the children.

## What leaves your instance

| To | What | Unless |
| --- | --- | --- |
| Anthropic | photos of pages and covers, text of the pages, search texts, summaries, unknown words, and the age range that a reader is asked for | the three settings above are not `anthropic` |
| Open Library | searches for books | `DOGEAR_BOOK_CATALOGUE` is `none` |
| Google Books | searches that Open Library cannot answer | off by default |
| Wiktionary | unknown words, and the contact that you set | off by default |

The app stores the text of the pages and not the photos, unless you set
`DOGEAR_KEEP_PHOTOS`.

## Accounts

There is no public sign-up. Whoever runs the instance creates each account with a
command, which the guides show. An account is a `reader` or a `parent`. A parent
sees the reading of every reader and sets things for them, such as the birth date.

## Settings

With one server these go into `.env`, on Kubernetes into the ConfigMap
`dogear-settings` and, for the two keys, into Secrets. A component refuses to start
on a value that it does not know, and its log says which one.

| Setting | Values | On one server, when not set |
| --- | --- | --- |
| `DOGEAR_LLM_PROVIDER` | `anthropic`, `fixed`: asks the questions and checks summaries | `anthropic` |
| `DOGEAR_RECOGNISER` | `anthropic`, `fixed`, `none`: finds a book from a photo of its cover | `anthropic` |
| `DOGEAR_PAGE_READER` | `anthropic`, `fixed`, `none`: reads photos of pages | `anthropic` |
| `ANTHROPIC_API_KEY` | needed when one of the three is `anthropic` | |
| `DOGEAR_BOOK_CATALOGUE` | `open_library`, `none` | `open_library` |
| `DOGEAR_FALLBACK_CATALOGUE` | `google_books`, `none` | `none` |
| `GOOGLE_BOOKS_API_KEY` | needed for `google_books` | |
| `DOGEAR_DICTIONARY` | `wiktionary`, `none`: helps to explain unknown words | `none` |
| `DOGEAR_DICTIONARY_CONTACT` | a way to reach you, which Wiktionary asks for | |
| `DOGEAR_KEEP_PHOTOS` | `on` (seven days) or a number of days from 1 to 30: keeps photos and answers of the model, to look into a complaint | off |

Kubernetes has no defaults for the first three and the two catalogues: set all five.

Each task has a default model. These settings name another one:
`DOGEAR_PAGE_MODEL` (photos of pages), `DOGEAR_ASSESSMENT_MODEL` (questions and
summaries), `DOGEAR_PHOTO_MODEL` (covers), `DOGEAR_TEXT_MODEL` (search texts),
`DOGEAR_PAGE_BREAK_MODEL`, `DOGEAR_STORY_NOTE_MODEL`, `DOGEAR_RETELLING_MODEL`,
`DOGEAR_HARD_WORD_MODEL` and `DOGEAR_UNDERLINE_MODEL`.

**Does the app often ask for a new photo of a page that looks fine?** Try
`DOGEAR_PAGE_MODEL=claude-sonnet-5-6`. In a small comparison it wrongly marked 1 of
66 readings of whole pages, and the default model 26. It is slower and costs more.
