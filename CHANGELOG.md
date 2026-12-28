# Changelog

## 0.1.0-beta.2 (2026-12-28)

- Dictations that follow each other start faster: on a graphics card Cohere stays loaded for five minutes after you last talk, then frees the memory
- Less work for laptops: text is tidied sooner, the bar draws itself less often, and the speech model keeps loading quickly after you played a game
- Better suggestions for cards with 6 and 8 GB: a tidying model is suggested only when it fits beside the speech model
- Pasting no longer takes the focus for a moment, which made browsers flicker and showed an "Unknown" app in the dock
- Graphics cards are found with every driver, and AMD and Intel cards by name. Laptops with the free NVIDIA driver were taken for computers without a card, and got weaker models suggested
- In a narrow window the right edge is no longer cut off
- After the installation the app says that the bar needs one logout, with a button for it
- History asks "did you mean…?" when a word sounds like one of your names and Wordkeep was not sure enough to write it. A no is never asked again
- From the first stable version on, updates arrive with your system's own. A quiet "Update" in the sidebar says when one is waiting

## 0.1.0-beta.1 (2026-12-28)

The first early version. It works every day on the computer it was made on, and needs people to try it on others.

- The app: History, Names and Settings, in a white and a black look
- The bar shown while you talk, for GNOME 50
- Models: download, switch and delete them in the app, with a suggestion for this computer
- Ten online services with your own key, for speech, and four of them for the clean-up. Each of your two languages can use one, or a model on your computer
- The graphics memory is free while you are not talking. A switch keeps the models loaded instead
- Misheard words as tags, with no commas to type
- Report a problem or share an idea from Settings
- Listen to a dictation again, and let another model write it. Recordings stay on the computer for 7 days, with a switch to turn that off
- Nothing is written when nobody spoke
- Unusual words are compared with your names by sound, not by spelling
- Try your microphone in Settings: hear yourself, and read what it understood
- The models can be kept on another disk
- The app, the bar and the README in Turkish
- Clean-up models without Ollama: pick one in the app, and Wordkeep downloads and runs it, with no network port open
- Two languages at hand, each with its own model, and a shortcut that swaps them. Only models that speak a language are offered for it
- A first start: check the keys and the microphone, and Wordkeep gets the speech model that fits the computer. You can pick another one, a model that tidies, and the folder they go to
- Read your names aloud, and Wordkeep learns how they sound in your voice
- Everyday words can become a name only in sentences about it
- A package for Ubuntu 26.04 and Debian testing, with a tested Voxtype inside
- A hamster
- Clean-up that drops stutters and fixes names without rewording
