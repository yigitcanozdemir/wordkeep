<p align="center"><img src="assets/banner.svg" alt="Wordkeep. Dictation that keeps your words." width="100%"></p>

<p align="center">
  Press a shortcut, talk, and your words land where your cursor is.<br>
  Free, open source, and it runs on your own computer.
</p>

<p align="center">
  <a href="https://github.com/yigitcanozdemir/wordkeep/actions/workflows/checks.yml"><img src="https://github.com/yigitcanozdemir/wordkeep/actions/workflows/checks.yml/badge.svg" alt="Checks"></a>
  <img src="https://img.shields.io/badge/Linux-GNOME_50-1C1600?logo=gnome&logoColor=white" alt="Linux, GNOME 50">
  <img src="https://img.shields.io/badge/Python-GTK_4-1C1600?logo=python&logoColor=white" alt="Python and GTK 4">
  <img src="https://img.shields.io/badge/tracking-none-FFD61F?labelColor=1C1600" alt="No tracking">
  <a href="LICENSE"><img src="https://img.shields.io/badge/licence-MIT-FFD61F?labelColor=1C1600" alt="MIT licence"></a>
</p>

<p align="center">
  <a href="#try-it">Try it</a> &nbsp;·&nbsp;
  <a href="#how-it-keeps-your-words">How it works</a> &nbsp;·&nbsp;
  <a href="#what-comes-next">What comes next</a> &nbsp;·&nbsp;
  <a href="CONTRIBUTING.md">Contribute</a>
</p>

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/demo-dark.svg">
  <img src="assets/demo-light.svg" alt="Somebody presses Ctrl and Space while writing a message. A small bar listens, then the sentence appears in the message." width="100%">
</picture>

> [!NOTE]
> Wordkeep is young. It runs every day on Ubuntu 26.04 with GNOME 50, and there is no installer yet.

## What it does

- **Types for you in any app.** Press the shortcut once to start and once to stop. The text is pasted where your cursor is.
- **Leaves your sentences alone.** It drops "um" and stutters, and fixes names. It never rewords you.
- **Learns the names you use.** Select a wrong word, type the right one, and it knows it from then on.
- **Remembers what you said.** Search, copy or delete any dictation. You choose how long they are kept.
- **Suggests a model for your computer.** Pick another one, or use an online service with your own key.
- **Shows that it is listening.** A small bar with your voice and a timer, over any app.

<table>
  <tr>
    <td colspan="2"><img src="assets/history.png" alt="The History page: today's word count, the last dictation in a yellow block, and earlier dictations below"></td>
  </tr>
  <tr>
    <td colspan="2" align="center">Everything you said, ready to find and copy</td>
  </tr>
  <tr>
    <td width="50%"><img src="assets/listening.png" alt="Wordkeep listening, with a timer and a live voice line"></td>
    <td width="50%"><img src="assets/names.png" alt="The Names page, with the ways each name is misheard"></td>
  </tr>
  <tr>
    <td align="center">While you talk</td>
    <td align="center">The names it knows</td>
  </tr>
  <tr>
    <td colspan="2"><img src="assets/models.png" alt="The Models page, with one model suggested for this computer"></td>
  </tr>
  <tr>
    <td colspan="2" align="center">Models, with a suggestion for your computer</td>
  </tr>
</table>

## How it keeps your words

Many dictation apps let a language model rewrite what you said. Wordkeep does not trust the model with your sentence:

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/how-dark.svg">
  <img src="assets/how-light.svg" alt="You say: So um I asked cloud code to fix the the tests. A small model suggests: So I requested Claude Code to fix the tests. You get: So I asked Claude Code to fix the tests." width="100%">
</picture>

1. [Voxtype](https://github.com/peteonrails/voxtype) turns your voice into text with a local speech model.
2. Simple rules drop stutters and fix the names you taught it. A small local language model then suggests a tidier version.
3. Wordkeep compares the two, word by word. It accepts a dropped "um", punctuation, and a misheard name from your list. **Every other change is thrown away.**

If the language model is slow or missing, you get your original words. How the parts connect is drawn in [docs/architecture.md](docs/architecture.md).

## Private by design

Your voice, your text and your names stay on your computer. Wordkeep has no account, no server and no tracking. It goes online only when you check for updates or download a model. History is a plain file in your home folder, and you can turn it off.

**Online services are your choice.** On a slow computer you can use Groq, OpenAI, Mistral, Together AI, Deepgram, ElevenLabs, AssemblyAI, Soniox, xAI or your own server, with your own key. Your voice then goes to that company, and Wordkeep always shows "Online" when it does. Keys are kept in a private file on your computer.

## Try it

You need Linux with GNOME 50, Python 3, GTK 4.16 or newer, libadwaita, and [Voxtype](https://github.com/peteonrails/voxtype#readme) 1.4.3 with a speech model, running as a user service.

These are the steps by hand. They have not been tried on a fresh computer yet, so please [open an issue](../../issues) if one fails.

**1. Get Wordkeep and its font**

```sh
git clone https://github.com/yigitcanozdemir/wordkeep.git
cd wordkeep
mkdir -p ~/.local/share/fonts && cp fonts/MonaSans.ttf ~/.local/share/fonts/
```

**2. Open the app**

```sh
python3 app/wordkeep.py
```

Choose your shortcut and microphone in Settings.

**3. Add the bar, then log out and back in**

```sh
cp -r overlay ~/.local/share/gnome-shell/extensions/wordkeep@wordkeep.local
gsettings set org.gnome.shell disable-user-extensions false
```

After you log back in, switch on "Show the bar while I talk" in Settings.

**4. Add the clean-up (optional).** It needs [Ollama](https://ollama.com) and about 4 GB of graphics memory.

```sh
ollama pull qwen3.5:4b
cp cleanup/cleanup.py ~/.config/voxtype/ && chmod +x ~/.config/voxtype/cleanup.py
touch ~/.config/voxtype/terms.txt
```

Then switch on "Tidy what I say" in Settings.

## What comes next

Updates with one click, listening to a dictation again, and a first start that learns your names by hearing you say them. Then a package for Ubuntu, and other systems after it. The whole list is in the [roadmap](docs/roadmap.md).

## Contribute

Ideas, bug reports and code are welcome. Start with [CONTRIBUTING.md](CONTRIBUTING.md), and see [how the parts fit together](docs/architecture.md).

## Thanks

Wordkeep stands on [Voxtype](https://github.com/peteonrails/voxtype) by Peter Jackson, which does the recording, the speech recognition and the pasting. The letters are [Mona Sans](https://github.com/github/mona-sans) by GitHub.

Wordkeep is a separate project and is not made or endorsed by the people behind Voxtype.

## Licence

[MIT](LICENSE). Voxtype, Mona Sans and the [Lobe Icons](https://github.com/lobehub/lobe-icons) set keep their own licences, in [licenses/](licenses/). Company logos belong to their owners and only show whose model is used.
