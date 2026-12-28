# persona-test

> **This skill has moved.** It lives with all the others in [one repository](https://github.com/eneskir/one-braincell-addons/tree/main/skills/persona-test) and is kept up to date there.

AI personas try your app, site or design for the first time and show where people may get stuck. It does not replace testing with real people.

You know your own product too well to see what is confusing in it. Say "persona test" and your AI coding tool makes up three to five users, such as a newcomer, somebody in a hurry who presses the wrong button or somebody who uses only the keyboard. A separate helper plays each one. The helpers are not told why the design is the way it is, so they cannot be kind to it.

> **You:** persona test for the sign-up page
>
> **Claude Code:** Three testers: a first-time visitor on a phone, a shop owner in a hurry and somebody who uses only the keyboard.

Then your AI tool repeats every finding itself, drops the ones that are not real, fixes the errors and shows you before and after. New features and big changes wait for you.

## Set it up

In Claude Code, type these two lines:

```
/plugin marketplace add eneskir/one-braincell-addons
/plugin install persona-test@one-braincell-addons
```

Or copy it into your skills folder:

```
git clone https://github.com/eneskir/persona-test "$HOME/.claude/skills/persona-test"
```

Another tool: clone it anywhere and tell the tool to read its `SKILL.md` when you say "persona test".

## What you can test

| You have | The testers |
|---|---|
| An app or site that runs | Use it, on a copy of the data |
| Screens from Figma or another design tool | Look at pictures of them in order |
| Icons, logos or variants | Say what each one means to them and which ones they mix up |

Say "only look" if you want the report and no fixes.

## Good to know

- **The testers are AI.** They can show that a word is unclear or that a step is easy to miss. They cannot tell you whether people like or need your product.
- **It costs a lot of tokens.** Five testers who use a real program can take half an hour. It never starts on its own.
- **It can press buttons.** For a page or a site, `use.py` opens it in the browser you already have (Chrome, Edge, Brave or Chromium), hidden and with an empty profile that is deleted afterwards. The testers press only what can be seen and look at a picture after every step. A live site stays closed to them unless you allow it, and a page on your computer can load pictures, fonts and scripts from outside but not talk to a service there. You need Python 3.10 or newer for this part. For other programs the AI tool writes a small script of its own.

## What has been tried

Claude Code on Windows, with invented products:

- **Four pictures** of an app for sharing travel costs. Three testers found the unclear words, an error message that says nothing and a button that closes the trip for everybody without asking.
- **A page with orders of a plant shop**, which three testers used for about 100 steps in six minutes: a newcomer, somebody in a hurry on a phone and somebody at 200% zoom. All three found that the main buttons lead nowhere and that the number of late orders does not match the list. They missed one error that an earlier round on pictures had found: pressing "New order" twice leaves it stuck.

- **A small program in a terminal window** for lending things to friends. Four testers, the last one after the fixes. They found that "Purge" erased the whole list without asking, that a word instead of a number stopped the program, and that nobody understood "Entity", "Dump" and "Resolve". These were fixed; new features such as removing one entry were left as questions. The helper programs of this round opened empty terminal windows on the screen, so the add-on now has a rule against that.

`use.py` was also run on pages made to trip it, such as one that hangs, one that asks something between two steps and one with links to a live site. The faults this showed are fixed, except that a question in a second window can still hold up the round. It cannot pick a file for an upload, and it stays in the first window when a page opens another.

In the first two rounds no file was changed. The way of working is older than this add-on: it was used by hand on several apps and sites before. Programs with windows of their own, other AI tools, macOS and Linux have not been tried with this version.

## Tests

Run `python -B -m unittest` in this folder. It checks the files and `use.py`, not how an AI tool follows the instructions. Tests that need a browser are skipped if there is none.

License: [MIT](LICENSE).
