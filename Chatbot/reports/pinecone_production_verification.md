# Pinecone Production Verification

## Status

Blocked: `PINECONE_API_KEY` was absent from both `.env` and the process environment during verification. The application therefore selected the ChromaDB compatibility shim.

## Local Migration Source

- Enhanced ChromaDB collection: 1652 vectors
- Base ChromaDB collection: 49 vectors
- Intended Pinecone upload count: 1652 vectors

## Code Verification

- Runtime backend messages now obtain the backend name from the instantiated store.
- A live Pinecone smoke test verifies that credentials select `PineconeVectorStore` and that the index has vectors; it is skipped when credentials are absent.

## Outstanding Live Checks

- Create/connect to the Pinecone index and upload the 1,652 enhanced vectors.
- Confirm Pinecone vector count equals the source count.
- Run the smoke test and full suite with `PINECONE_API_KEY` configured.
- Compare top-3 retrievals for five representative queries between ChromaDB and Pinecone.
