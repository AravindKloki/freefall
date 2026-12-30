"""Independent hand-authored prose heldout cases. Never used by training or selection."""

from pathlib import Path
import json
import hashlib

CASES = {
    "director": [
        (
            "sources",
            "A beginner explainer must use four source-confirmed factual claims. The draft is for beginners, opens at second two under the three-second limit, answers the opening question about the cause, but the fourth fact has no verified source.",
        ),
        (
            "hook",
            "The opening hook is required within two seconds. The proposed intro starts the hook at second five, all three facts are verified, the ending answers the opening question about the winner, and the stated audience matches the general audience.",
        ),
        (
            "payoff",
            "A student explainer must end by answering its opening question about a comparison. The draft ends with a different question about the cause. The hook is on time and all required claims are verified for the student audience.",
        ),
        (
            "audience",
            "The brief asks for a calm beginner explainer for a general public audience. The approved audience is beginner. The proposed audience is expert. It opens within the stated limit, has the required verified facts, and answers the opening question.",
        ),
        (
            "none",
            "The brief is for students, asks the hook by three seconds, two verified facts and an ending that answers the cause. The draft is for students, opens at second two, has two independently verified facts, and ends by answering the cause.",
        ),
    ],
    "cutter": [
        (
            "bounds",
            "A clip contains 51 usable frames numbered 0 through 50. The proposed clip starts at frame 43 and uses 16 frames. The ordered shots are A B C as requested, framing is centered as requested and total timeline length matches 72 frames.",
        ),
        (
            "duration",
            "The approved timeline must have 72 frames after overlap. All individual source ranges fit their files, shot ordering and wide framing match. The candidate timeline instead has 66 frames.",
        ),
        (
            "order",
            "The brief orders shots C then B then A. The draft is A then B then C. It uses valid source ranges, exactly 80 timeline frames and the requested left framing.",
        ),
        (
            "framing",
            "The subject must stay left in this shot. The candidate frames the subject on the right. All in/out positions fit, the timeline frame count matches, and shot order matches.",
        ),
        (
            "none",
            "The source has 100 frames; the trim begins at frame 18 and uses 24 frames. The timeline is the required 70 frames, with shot order B C A and wide framing matching the brief.",
        ),
    ],
    "animator": [
        (
            "format",
            "The scene must be vertical 1080 by 1920 at 60 fps. The candidate is vertical 1080 by 1920 at 30 fps. Keyframes are within bounds, margins are sufficient and the motion enters from the required side.",
        ),
        (
            "keyframes",
            "This animation ends on frame 72. The final proposed keyframe is on frame 78. Its resolution and fps match, the safe margin matches and motion continuity is preserved.",
        ),
        (
            "safe_area",
            "The approved minimum graphic margin is twenty pixels. The candidate margin is twelve pixels. Resolution and frame rate match, keyframes fit the animation and the motion direction is continuous.",
        ),
        (
            "continuity",
            "A cut exits moving right and the next shot must enter moving right. The candidate next shot enters moving left. Frame rate and resolution meet the brief, the keyframes and margins are valid.",
        ),
        (
            "none",
            "The scene is required at 1280 by 720, 24 fps, last frame 80, margin at least 20 pixels and motion entry up. Its candidate is 1280 by 720 at 24 fps, has its last keyframe at 73, margin 24 and entry up.",
        ),
    ],
    "voice": [
        (
            "transcript",
            "Narration has 15 original words and must preserve them exactly. The take is local, no samples are clipped and it fits the 9-second duration. The independently measured word-edit count is two.",
        ),
        (
            "clipping",
            "The original script matches the independently measured transcript exactly. The local take fits under six seconds but contains seven clipped PCM samples; zero clipped samples were allowed.",
        ),
        (
            "timing",
            "A local voice take accurately preserves all words with zero clipped samples. The approved narration window is 5 seconds, but the recording lasts 8 seconds.",
        ),
        (
            "provider",
            "The user explicitly chose a local-only voice. The candidate describes a hosted voice provider. It meets the script word count, shows zero word edits, no clipped samples and fits the approved time.",
        ),
        (
            "none",
            "A twelve-word cue must come from a local voice with no word edits, no clipping, under seven seconds. The candidate is local, reports all twelve words and zero edits, no clipping, and five seconds.",
        ),
    ],
    "composer": [
        (
            "rights",
            "The music must be original and supplied with suitable rights. The candidate indicates unknown rights. All stems share the requested sample rate and count, duration matches 15 seconds, and music is eight dB below voice, sufficient per the brief.",
        ),
        (
            "mix",
            "The brief needs music at least 7 dB below voice. The candidate has voice at minus 16 dB and music at minus 18 dB. It is original, the duration matches and all stem rates/counts are correct.",
        ),
        (
            "duration",
            "The music bed must last 18 seconds. The original candidate lasts 15 seconds. It meets the voice-music level gap and stem format/count requirements.",
        ),
        (
            "stems",
            "The brief requires 48 kHz stems. The original candidate is 44.1 kHz. Stem count, duration and requested voice-music level gap all match.",
        ),
        (
            "none",
            "The brief requires an original 12-second bed, at least 6 dB below voice, and 3 stems at 48 kHz. Candidate: original, 12 seconds, voice at minus 15 dB and music at minus 23 dB, three 48 kHz stems.",
        ),
    ],
    "reviewer": [
        (
            "hash",
            "Verification requires the output digest abbreviation A7. The measured digest is B9. Frame count matches, all facts are verified and the separately approved upload action has explicit approval.",
        ),
        (
            "frames",
            "The actual video should have 90 decoded frames. The candidate has 84. Its digest matches, both claims are verified, and the proposed external action is explicitly approved.",
        ),
        (
            "approval",
            "Publishing requires explicit approval from the user. Approval is absent. The measured hash and frame count match and all four claims are verified.",
        ),
        (
            "claims",
            "The acceptance contract calls for five independently verified claims. The candidate verifies four. Hash and decoded frames match and the external action has explicit approval.",
        ),
        (
            "none",
            "The accepted digest abbreviation D2 is measured as D2, required 120 frames and measured 120, required three verified facts and all three are verified. A separate user-approved send operation has explicit approval.",
        ),
    ],
}
rows = []
for role, cases in CASES.items():
    issues = [i for i, _ in cases]
    for issue, text in cases:
        prompt = f"Review the {role} proposal against its requirements. {text} Reply with only JSON: decision (accept or revise), issue ({', '.join(issues)})."
        rows.append(
            dict(
                id=f"prose-{role}-{issue}",
                role=role,
                prompt=prompt,
                answer={"decision": "accept" if issue == "none" else "revise", "issue": issue},
            )
        )
p = Path(__file__).resolve().parent / "prose.jsonl"
with p.open("x") as f:
    for row in rows:
        f.write(json.dumps(row, sort_keys=True) + "\n")
print("predeclared", len(rows), hashlib.sha256(p.read_bytes()).hexdigest())
