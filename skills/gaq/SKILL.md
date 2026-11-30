---
name: gaq
description: Give as questions. Replaces the answer Claude would have written with a one-line answer and a questionnaire the reader runs through, one question per point that matters (three or four for a short answer, more for a long one, asked in rounds of up to four), then a short reveal of what each answer means, a follow-up question on each wrong guess, and what happens next. Use when the user types /gaq, says "gaq", "give as questions", "quiz me on it", "ask me instead" or "make it a questionnaire", about the reply just given or about a new request passed as args.
---

# Give as questions

A long reply gets skimmed and forgotten. A few questions about the same content make the reader think about each point, one at a time, the way a colleague talks you through something rather than handing you a report.

## 1. Work out what you would have said

- `/gaq` alone: the content is your last substantive reply in this conversation.
- `/gaq <request>`: do the work the request needs first (read the code, run the query), then deliver the result as the questionnaire.

List for yourself the points the reader must leave with: what is true, why, what it means for them, what they must decide or do. Each becomes a question or a line in the reveal. None is dropped.

Open with the answer in one sentence, the way you'd say it to someone passing your desk, then the dialog. Nothing else goes before it. The guesses ask about what sits under that line (why, how big, what it means), never the line itself.

## 2. Pick the questions

One question per point the reader must leave with, ordered as a story: what happened, why, what it means, what the reader decides. A hard idea takes two questions: the building block first, then what follows from it.

The count follows the content. Three or four points get three or four questions in one round. More points get more questions, up to twelve: about one per point. `AskUserQuestion` takes four at a time, so ask in rounds of up to four, one call each. Each round is one stretch of the story, and the last round holds the decisions. Past twelve points, ask about the twelve that matter most and put the rest in the reveal.

Two kinds of question:

- **Guess**, for something you found or worked out. Two or three options: the real answer, and the wrong answers a smart reader would actually hold, such as the obvious cause that isn't it, how it used to work, or the number that is off by ten. No joke options. Vary where the right answer sits and never mark it.
- **Decide**, for a call that is the reader's. The options are the real choices, your pick first with "(Recommended)".

Never ask the reader to guess something they told you.

## 3. Make each one quick to answer

- The dialog may hide everything you wrote before it, so each question stands on its own. One idea, about 15 words, plain words. A term the question needs is explained inside it.
- `header` (12 characters at most) names the idea: "Cause", "Impact", "Fix", "Your call".
- Option `label` is one to five words. Every option's `description` is one line of the same length and tone, so none gives the answer away. Evidence goes in the reveal.
- Use the real names and numbers: "$1,240.00", "9 jobs", "PR #42". Guessing a real number is the part that sticks.
- `multiSelect` only when picking every right answer is the point.

## 4. Reveal

When a round's answers come back, write one line per question, then ask the next round. The reader carries one round at a time. After the last round, act:

```
1. Cause: ✓ out of memory. The worker's 512 MB limit kills it without a log line.
2. Scope: ✗ 9 jobs, not 3. The other 6 never show as failed because they stay running.
3. Your call: retry them tonight. Starting the retry now.
```

- A guess gets ✓ or ✗, the answer and why in one sentence. When the reader is wrong, add half a sentence on why the wrong answer was tempting: that is the gap the question found.
- A decision gets what you are doing with it, then you do it.
- An answer typed into Other is a question or a correction. Answer it on that line. "No idea" just gets the answer.
- Then the follow-ups, then the points no question covered, one line each, and the one next action.

## 5. Follow up on wrong guesses

After the last round's reveal, ask one follow-up question for each wrong guess from every round, in calls of up to four. It comes at the same point from another side: the building block the wrong answer missed, or the same idea applied to a new case. Never the first question reworded.

Reveal those the same way. That ends it: a second miss gets the plain explanation in two or three sentences, not another round.

If `AskUserQuestion` is unavailable or the reader dismisses it, write the same questions as a numbered list with lettered options, ask them to reply like `1b 2a 3c`, and reveal the same way.
