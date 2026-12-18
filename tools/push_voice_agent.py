"""Create or update the Primer's ElevenLabs voice agent from data/voice/agent.json.

    python tools/push_voice_agent.py [--env PATH]

Reads ELEVENLABS_API_KEY from the environment, or from the .env file at the
repository root (or PATH). The first run creates the agent and writes its id
back into agent.json; later runs update that same agent in place.
"""
import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFINITION = ROOT / "data" / "voice" / "agent.json"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--env", type=Path, default=ROOT / ".env")
    args = parser.parse_args()

    from dotenv import load_dotenv
    load_dotenv(args.env, override=False)
    try:
        from elevenlabs import ElevenLabs
    except ImportError:
        print("This tool needs the ElevenLabs SDK, which the app itself does not use:\n"
              "  pip install elevenlabs==2.85.0", file=sys.stderr)
        return 1

    spec = json.loads(DEFINITION.read_text())
    fields = {k: spec[k] for k in ("name", "conversation_config", "platform_settings")}
    client = ElevenLabs()
    if spec.get("agent_id"):
        client.conversational_ai.agents.update(agent_id=spec["agent_id"], **fields)
        print("Updated agent", spec["agent_id"])
    else:
        agent = client.conversational_ai.agents.create(**fields)
        spec["agent_id"] = agent.agent_id
        DEFINITION.write_text(json.dumps(spec, indent=2, ensure_ascii=False) + "\n")
        print("Created agent", agent.agent_id)
    return 0


if __name__ == "__main__":
    sys.exit(main())
