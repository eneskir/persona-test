---
name: persona-test
description: 'Persona test with AI: 3 to 5 made-up users, each played by its own helper that does not know why the design is the way it is, try an app, a site, a screen design, icons or variants for the first time and show where people may get stuck. The findings are then checked, fixed and reported. Use it only when the user asks for it: "persona test", "do some persona tests", "try it like a user", "would a first-time user get this?". Never start it on your own, because it costs a lot of tokens. It is not a code review and not a review by an expert.'
---

# Persona test

The testers are AI, not people. They find where a person may get stuck. They never prove that people like or need something. Never call the round user research, in a report, a case study or a post.

If your tool has no helpers (subagents), play the testers yourself, one after another. Say in the report that you already knew the product.

## 1. Plan the round

- **Kind.** A program or site that runs: the testers use it. A design file, still screens, icons or variants: the testers look at pictures.
- **Size.** Three testers for one flow, screen or component. Five for a whole product or before a release. More only if the user asks.
- **Testers.** Take them from the people the product is for: README, store text, project notes. Give each a role, skill from 1 to 5, a device or window size, a language, one condition (only the keyboard, 200% zoom, a slow network, in a hurry) and one goal. Call them by their role, never by a person's name. Always include:
  - a newcomer with skill 1 who has never seen this kind of product;
  - somebody who does it wrong: clicks the wrong thing, cancels, presses twice, closes windows, mixes up the terms;
  - if the product has several languages, a tester in each of the two main ones.
- **Tasks.** Five to ten, written as what the person wants, never with the name of a button or the way to do it. Include a mistake to undo, coming back the next day and using the result after it is saved. For variants or icons, ask what each one means, which one fits its task and which ones get mixed up.
- **An earlier round.** Read its report first. Take new roles, repeat the tasks that failed and do not count again what was left as it is on purpose.

Tell the user in one line who the testers are and that a round with five of them can take half an hour. Then start without waiting.

## 2. Prepare

- **A copy to break.** Every tester gets a copy of the data, a port if one is needed and a folder of its own. Point everything the product writes (exports, uploads, saves) into that folder. Make one harmless save and see that the real folder did not change. What cannot be pointed there is not tested.
- **Nothing real.** No real account, message, post, payment or deletion.
- **Not on the user's screen.** Use a hidden browser or window. This also holds for helper programs that stay running and for what they start: on Windows start them with `CREATE_NO_WINDOW`, not with `DETACHED_PROCESS`, which opens an empty terminal window for each. When the round is over, stop every helper and see that none is left. If only the real mouse works, ask the user first and say how long it takes.
- **A way to use it.** For a page or a site, `use.py` beside this file: it opens the page in a hidden browser that stays open, presses the words that can be seen, types, and saves a picture after every step (`python <this folder>/use.py --help`). One folder for each tester, `close` at the end. For any other program, write one small script that does the same. Try it on one task before you start the testers.
- **It does not run?** Then ask the user for the permission it needs, or make a picture round and say so in the first line of the report. A picture round is never called hands-on.
- **Pictures.** For a picture round, take fresh pictures of the final state in the order of the flow, each with its size and what was pressed before it. Include the empty, error and done states that exist. Name variants only A, B, C. A letter stays with its variant, only the order differs from tester to tester.

## 3. Start the testers

- One helper for each tester, side by side. The brief is [brief.md](brief.md) with the blanks filled in.
- The brief never holds the reasons behind the design, known problems, the answer you expect or the variant somebody prefers.
- Testers change no file of the product. Each one writes only in its own folder.

## 4. Check before you believe

- Merge: the same place with the same effect is one finding, with the number of testers who hit it.
- Repeat every finding yourself in the product. In a picture round, look at the picture. A fault of the script, the copy or the picture is dropped, with the reason. What you cannot repeat is "not confirmed" and is not fixed.
- Lost work or data: first try again with the exact steps and speed of the tester, and look for the cause in the code. Still not found? Tell the user.
- Severity: 3 stops the task, loses work or misleads. 2 costs time or trust. 1 is small.

## 5. Fix

- Asked only to look? Then change nothing and report.
- Errors, misleading words, missing feedback and broken states: fix them, the worst first, each with a test or a fresh picture.
- A small visible change: make it and show before and after. A new screen, a big change of the layout or a new feature waits for the user. A wish is an idea for the user and never a task, however many testers share it.
- What the testers praised stays as it is.
- After fixing something with severity 3, one fresh tester repeats only the tasks that failed and is not told that anything changed. Do this once, then report what is still open.

## 6. Report

Save it in the project where its other notes are, or as `persona-test-<date>.md`. Sections: Testers, Fixed, Left as it is and why, Dropped and why, Not confirmed, For you to decide, Checked, Not checked. "Not checked" always names a real person, and a screen reader or touch if nobody tried them.

In the chat, keep it short: the three to five stumbles that mattered and what you did about them, a picture before and after for every visible change, then the decisions that belong to the user, each with your suggestion. Say once that the testers were AI.
