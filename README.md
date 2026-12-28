<p align="center"><img src="assets/banner.svg" alt="Wordkeep. Dictation that keeps your words." width="100%"></p>

<p align="center">
  Dictation for Linux that anyone can use.<br>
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
  <a href="#why-wordkeep">Why</a> &nbsp;·&nbsp;
  <a href="#install">Install</a> &nbsp;·&nbsp;
  <a href="#how-it-keeps-your-words">How it works</a> &nbsp;·&nbsp;
  <a href="#what-comes-next">What comes next</a> &nbsp;·&nbsp;
  <a href="CONTRIBUTING.md">Contribute</a> &nbsp;·&nbsp;
  <a href="README.tr.md">Türkçe</a>
</p>

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/demo-dark.svg">
  <img src="assets/demo-light.svg" alt="Somebody presses Ctrl and Space while writing a message. A small bar listens, then the sentence appears in the message." width="100%">
</picture>

> [!NOTE]
> Wordkeep is young. It runs every day on Ubuntu 26.04 with GNOME 50, and this is its first release. If something goes wrong, please [say so](../../issues).

## Why Wordkeep

Good speech models are free now, but using them on Linux often means a terminal and a settings file. Wordkeep puts them in an app you can understand at first look.

- **Easy from the first minute.** One shortcut to start and stop. Your microphone, shortcut, models and names are all in one window, with no settings file to edit.
- **Your sentences stay yours.** It drops "um" and stutters and fixes names. It never rewords you, and [code checks that](#how-it-keeps-your-words), not a promise in a prompt.
- **It learns your names and your accent.** Read your names aloud once, and it knows how they sound in your voice. When it still hears one wrong, select the word and type the right one.
- **Two languages, one shortcut.** Pick two, give each the model that knows it best, and swap with a second shortcut. The app itself speaks English and Turkish.
- **You can see what it does.** A small bar shows that it is listening. The Models page shows what runs on your graphics card and how much memory it takes.
- **It picks a model for your computer.** Change it with one click, or use an online service with your own key if your computer is slow.
- **Nothing you say is lost.** Search, copy or delete any dictation. You choose how long they are kept.
- **Light.** A native Linux app. With one switch, the models leave your graphics memory while you are not talking.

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

Your voice, your text and your names stay on your computer. Wordkeep has no account, no server and no tracking. The app goes online only when you download a model. New versions are found by your system, which asks GitHub for them together with its own updates. History is a plain file in your home folder, and you can turn it off.

**Online services are your choice.** On a slow computer you can use Groq, OpenAI, Mistral, Together AI, Deepgram, ElevenLabs, AssemblyAI, Soniox, xAI or your own server, with your own key. Your voice then goes to that company, and Wordkeep always shows "Online" when it does. Keys are kept in a private file on your computer.

## Install

For Ubuntu 26.04, and Debian testing with GNOME 50, on a 64-bit Intel or AMD computer.

1. Download `wordkeep_…_amd64.deb` from the [newest release](../../releases/latest). Wordkeep is young: until the first stable version is out, that page lists the early ones, marked "Pre-release".
2. Open a terminal in the folder where it is, and install it:

   ```sh
   sudo apt install ./wordkeep_*_amd64.deb
   ```

3. Log out and back in, so your desktop finds the bar. Then open **Wordkeep**.

The first start sets your keys and your microphone, and downloads the speech model that fits your computer. You can pick another model there, a model that tidies better than the simple rules, and a folder on another disk. All of it can be changed later under **Models**.

The speech engine, [Voxtype](https://github.com/peteonrails/voxtype), is in the package. If you already run Voxtype yourself, Wordkeep uses yours and leaves its settings in place.

**Trying new things first:** early versions, such as `0.2.0-beta.1`, are on the [releases page](../../releases). Published files cannot be changed afterwards.

**Updating:** from 0.1.0 on, new stable versions arrive with your system's own updates. Until then, install the newer package the same way. **Removing:** `sudo apt remove wordkeep`. Your history, names and models stay in your home folder.

To run it from the source instead, see [CONTRIBUTING.md](CONTRIBUTING.md#run-it-and-test-it).

## What comes next

Packages for Fedora and Arch. Then a better ear for English words inside other languages, and History asking "Did you mean…?" when it is unsure about a name. The whole list is in the [roadmap](docs/roadmap.md).

### Where it runs

The aim is the same simple app on every desktop.

| System | |
|---|---|
| Ubuntu 26.04 with GNOME 50 | Works today |
| Debian testing with GNOME 50 | The package installs. Tell us how it runs |
| Fedora and Arch | Next |
| KDE and Hyprland | Planned. The bar has to be built for each |
| macOS | Later |

## Contribute

Ideas, bug reports and code are welcome. Start with [CONTRIBUTING.md](CONTRIBUTING.md), and see [how the parts fit together](docs/architecture.md).

## Thanks

Wordkeep stands on [Voxtype](https://github.com/peteonrails/voxtype) by Peter Jackson, which does the recording, the speech recognition and the pasting. The letters are [Mona Sans](https://github.com/github/mona-sans) by GitHub.

Wordkeep is a separate project and is not made or endorsed by the people behind Voxtype.

## Licence

[MIT](LICENSE). Voxtype, Silero VAD, Mona Sans and the [Lobe Icons](https://github.com/lobehub/lobe-icons) set keep their own licences, in [licenses/](licenses/). Company logos belong to their owners and only show whose model is used.
