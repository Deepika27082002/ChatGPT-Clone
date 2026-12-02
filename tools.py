import math
from dotenv import load_dotenv
from typing import Annotated,Literal
from langchain_core.tools import tool
from langchain_tavily import TavilySearch
from database import save_memory,search_memory
from rag import add_document_to_rag,retrieve_from_rag
load_dotenv()

CURRENT_THREAD_ID="default"

def set_current_thread_id(thread_id:str):
    global CURRENT_THREAD_ID
    CURRENT_THREAD_ID=thread_id


web_search=TavilySearch(
    max_results=5,
    topic="general",
    search_depth="advanced"
    
)

@tool
def calculator(expression:str)->str:
    """
    Useful for simple math calculations.
    Input should be a valid math expression
    Example 2+2 ,math.sqrt(4) """
    try:

        allowed={
            "math":math,
            "abs":abs,
            "round":round,
            "min":min,
            "max":max,
            "sum":sum
        }
        result=eval(expression,{"__builtins__":None},allowed)
        return str(result)

    except Exception as e:
        return f"Calculation error: {str(e)}"


@tool
def search_uploaded_documents(query:str)->str:
    """
    Search uploaded documents for relevant information.
    Use this when the user asks about uploaded PDFs,Docx,TXT,notes,files or documents.
    """
    return retrieve_from_rag(
        query=query,
        thread_id=CURRENT_THREAD_ID
    )
@tool
def remember_this(memory:str)->str:
    """
    save an important user preference or fact into long-term memory.
    use this when the user asks you to remember something or tells you something important.
    """
    return save_memory(

        thread_id=CURRENT_THREAD_ID,
         memory=memory)

@tool
def recall_memory(query:str)->str:
    """
    Recall important information from previous conversations.
    Use this when the user asks about previous conversations.
    """
    return search_memory(
        thread_id=CURRENT_THREAD_ID,
        query=query
    )

tools=[
    calculator,
    search_uploaded_documents,
    remember_this,
    recall_memory,
    web_search
]