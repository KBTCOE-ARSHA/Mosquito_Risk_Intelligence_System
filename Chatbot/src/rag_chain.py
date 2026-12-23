"""
RAG Chain combining retrieval from vector store and LLM response generation via the configured text client.
"""

from dotenv import load_dotenv
from langchain_core.prompts import PromptTemplate
from langchain_core.runnables import RunnablePassthrough

load_dotenv()

from src.llm import create_text_generator

RAG_PROMPT_TEMPLATE = """You are an assistant for Nashik government officials addressing mosquito control, species info, and hotspots.
Use the following context to answer the question. If you do not know the answer, state that clearly.

Context:
{context}

Question:
{question}

Answer:"""

def build_rag_chain(retriever):
    """Builds and returns a LangChain RAG pipeline."""
    llm = create_text_generator()

    def generate(prompt_value):
        result = llm.generate(prompt_value.to_string())
        if not result.get("success"):
            raise RuntimeError("Text generation failed")
        return result["response"]

    prompt = PromptTemplate.from_template(RAG_PROMPT_TEMPLATE)
    
    chain = (
        {"context": retriever | format_docs, "question": RunnablePassthrough()}
        | prompt
        | generate
    )
    return chain

def format_docs(docs):
    return "\n\n".join(doc.page_content for doc in docs)
