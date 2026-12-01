# Brief — Aye: Blockchain-Based Voting System

**How to read this:** this says what to build and why, not how. The team builds
from this alone; every implementation decision is theirs, except where a line
below is stated as a requirement.

## 1. The goal
A small, convincing voting system for a graded school demonstration: a
class-sized electorate votes once on a yes/no question, sees the tally move
live, and can trust that no one can secretly change the result afterwards.

## 2. Tone
Trustworthy and quiet — like an election authority's site, not a startup launch
page. Sober, high-contrast, no gimmicks, no emoji, no confetti. Every screen
should look like something a public office would put its name on; the result
page in particular should read like an official record an examiner would accept
as evidence.

## 3. Requirements

**The election**
- One election at a time, one yes/no question, a few dozen voters who are known
  to the organizer by name.
- Before opening, the organizer sets the question and the voter list; after
  opening, the question and list are fixed.
- The vote closes when the organizer closes it — from that moment, no further
  ballots are accepted.

**The voter**
- Voters reach the ballot through a link on their own phone, sign in with their
  own account, and land directly on the ballot.
- One ballot per voter, submitted once. A second attempt is refused with a clear
  message.
- Nobody — not the voter, not the organizer — can see afterwards how a specific
  person voted, and no screen ever displays a name next to a choice.
- A voter may not change or withdraw a ballot once submitted.
- Right after submitting, the voter sees the running tally update to include
  their ballot. That is their confirmation that it counted, without their
  choice being revealed.

**The organizer**
- A console that covers the full arc: create an election with its question,
  build the voter list, see who has voted (and only that — never what), open,
  close, publish the result.
- The tally updates live while the election is open, in front of the room.

**The record**
- It must be a blockchain-based system — tamper-evident and append-only, so that
  an alteration to an already-recorded ballot is detectable rather than silently
  absorbed.
- The published result states the question, the turnout, and the yes/no counts
  and shares, and is checkable against the recorded ballots by anyone looking at
  it.

**Copy**
- All interface text in English, plain and formal — the register of an official
  notice, not of a product. No marketing language, no exclamation marks.

## 4. What "good" looks like
- An examiner who has never heard the concept follows the whole thing without
  explanation: "you log in, you vote, the counter moves, the result is sealed."
- It holds up under a live, simultaneous vote — several people on school wifi at
  once, nothing hanging, nothing lost, no screen that has to be refreshed
  manually to make sense.
- The result page is the one thing you'd screenshot and hand in: legible,
  official, unambiguous.
- The question "why does this need a blockchain?" is answered by showing rather
  than asserting: an altered ballot is visibly caught by the count check.
- Nothing about the demo needs an apology — no placeholder text, no dead
  buttons, no "that part isn't finished".

## 5. Privacy & responsibility
- Voter identities are personal data even in a demo. Use only fictional voters
  unless every real person has agreed.
- The system must ensure that no record links a voter to their choice — the
  property the whole product is about.
- It must never be presented or reused as suitable for a real election. The demo
  shows a principle, not a certifiable system.

## 6. Out of scope
- No use in any real election.
- Browser only: no native apps, no offline voting, no printed ballots.
- No changing, withdrawing or re-casting a vote after submission.
- No more than one election at a time.
- No ballot types beyond a single yes/no question.
- No translation or multi-language support.

## 7. Acceptance — what the client will try
1. Create an election with a question and ~30 fictional voters, open it, and
   read the question on a phone.
2. Sign in as one voter, cast a ballot: the tally moves immediately and that
   voter can no longer vote.
3. Two voters submit at the same moment: both are counted, both see an updated
   tally.
4. Close the election: a further attempt is refused with a message that the vote
   is closed.
5. Publish: a result page showing question, turnout and the yes/no split, with a
   count check confirming it matches the recorded ballots.
6. Change a recorded ballot outside the app, then re-run the count check: the
   mismatch is reported, not hidden.
7. Sign in as the organizer: the voter list shows who has voted, and nothing
   anywhere shows what anyone chose.

## 8. Deliverables
The working product, plus a README containing only what's needed to run the
demo: how to start it, how to reset between runs, and the demo script with its
voter accounts.
