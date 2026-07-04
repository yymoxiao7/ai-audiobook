import argparse
import requests
import ormsgpack


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--url", default="http://127.0.0.1:8080/v1/tts")
    parser.add_argument("--text", required=True)
    parser.add_argument("--output", required=True)
    parser.add_argument("--format", default="wav")
    parser.add_argument("--chunk_length", type=int, default=200)
    parser.add_argument("--top_p", type=float, default=0.7)
    parser.add_argument("--temperature", type=float, default=0.7)
    parser.add_argument("--seed", type=int, default=None)
    args = parser.parse_args()

    data = {
        "text": args.text,
        "references": [],
        "reference_id": None,
        "format": args.format,
        "chunk_length": args.chunk_length,
        "top_p": args.top_p,
        "temperature": args.temperature,
        "repetition_penalty": 1.2,
        "normalize": True,
        "streaming": False,
        "max_new_tokens": 1024,
        "use_memory_cache": "off",
        "seed": args.seed,
    }

    response = requests.post(
        args.url,
        data=ormsgpack.packb(data),
        headers={"content-type": "application/msgpack"},
        stream=False,
        timeout=120,
    )

    if response.status_code == 200:
        out_path = f"{args.output}.{args.format}"
        with open(out_path, "wb") as f:
            f.write(response.content)
        print(f"Audio saved to {out_path}")
    else:
        print(f"Request failed: {response.status_code}")
        print(response.text)
        raise RuntimeError("Fish Speech TTS failed")


if __name__ == "__main__":
    main()
