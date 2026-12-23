"""Check retrieval imports without reading app settings or constructing stores."""
from importlib import import_module


def check(loader=import_module):
    failed = False
    for module, symbol in (("langchain_huggingface", "HuggingFaceEmbeddings"),
                           ("langchain_chroma", "Chroma")):
        try:
            getattr(loader(module), symbol)
        except Exception as exc:
            print(f"{module}: {type(exc).__name__}")
            failed = True
        else:
            print(f"{module}: OK")
    if failed:
        print("Install the Chatbot requirements in this interpreter's virtual environment.")
    return int(failed)


if __name__ == "__main__":
    raise SystemExit(check())
