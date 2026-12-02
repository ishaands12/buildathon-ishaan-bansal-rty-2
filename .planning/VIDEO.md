# VIDEO SUBMISSION (required, tool working)
Specs not published in MU mail as of Dec 1: no official length, format, deadline or destination.
Plan: 2 min mp4 done by end of event. Confirm real specs in the Buildathon WhatsApp group (link in Nov 30 Road to YC mail). If specs differ, re-render, do not re-edit.

## Format (6 beats, ~2 min)
1. 0:00-0:15 Black screen, typewriter: "An LLM alone can't play 2048. It guesses. It fumbles. It loses."
2. 0:15-0:45 Typewriter narrates; each harness part lights up as typed (tools -> tool calls, memory -> notes file, guardrails -> caught illegal move).
3. 0:45-1:15 Live 2048 on the dashboard: one error caught (red), RECOVERY fires, strategy note rewrites on screen. The proof shot.
4. 1:15-1:25 Hard cut to black. Typewriter, slow: "when there's ishaan, you know there's more."
5. 1:25-1:45 The reveal: full dashboard, all pipeline panels visible with animated lines between them. 2048 swaps to Wordle live, no code change.
6. 1:45-2:00 End card: "A harness for harnesses." + eval table + "chess drops in next."

## Production: the video records itself (no OBS, no CapCut)
One record.py, written by the coding agent in Phase 6 (~1 hour):
1. Opens the typewriter intro as an auto-playing HTML page, captured frame by frame.
2. Drives the harness on a SEEDED run so the illegal move and RECOVERY happen on cue (same take every time); Playwright records the dashboard.
3. Generates the tagline card and end card as HTML frames the same way.
4. ffmpeg stitches clips into the final mp4 (music = ffmpeg audio overlay, optional).

Files: video/intro.html video/tagline.html video/endcard.html record.py out/final.mp4
