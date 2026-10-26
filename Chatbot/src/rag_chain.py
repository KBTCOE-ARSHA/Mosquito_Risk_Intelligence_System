"""
RAG Chain combining retrieval from vector store and LLM response generation via Ollama.
"""

import os
from dotenv import load_dotenv
from langchain_community.llms import Ollama
from langchain_core.prompts import PromptTemplate
from langchain_core.output_parsers import StrOutputParser
from langchain_core.runnables import RunnablePassthrough

load_dotenv()

from src.llm import TextModelProfile

RAG_PROMPT_TEMPLATE = """You are an assistant for Nashik government officials addressing mosquito control, species info, and hotspots.
Use the following context to answer the question. If you do not know the answer, state that clearly.

Context:
{context}

Question:
{question}

Answer:"""

def build_rag_chain(retriever):
    """Builds and returns a LangChain RAG pipeline."""
    llm = Ollama(model=TextModelProfile.from_env().model)
    prompt = PromptTemplate.from_template(RAG_PROMPT_TEMPLATE)
    
    chain = (
        {"context": retriever | format_docs, "question": RunnablePassthrough()}
        | prompt
        | llm
        | StrOutputParser()
    )
    return chain

def format_docs(docs):
    return "\n\n".join(doc.page_content for doc in docs)
