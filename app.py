from datetime import datetime, timedelta, timezone
from typing import Annotated

import jwt
import os

from fastapi import Depends, FastAPI, Response, HTTPException, status, Query
#from fastapi import File, UploadFile
from fastapi.security import OAuth2PasswordBearer, OAuth2PasswordRequestForm
from fastapi.responses import RedirectResponse, PlainTextResponse

from jwt.exceptions import InvalidTokenError
from pwdlib import PasswordHash
from pydantic import BaseModel

from fastapi.openapi.utils import get_openapi

from user_management import UserManager, NewPasswordForm

from process_mining_api.test import test
from process_mining_api.process_mining_test import simple_bpmn
from process_mining_api.llm_response import QueryHandler #, ModelHandler

#from database import fake_users_db

##################################
# OpenAPI-Documentation
##################################


tags_metadata = [
    {
        "name": "users",
        "description": "Operations with users. The **login** logic is also here.",
    },
    {
        "name": "queries",
        "description": "The user-queries are in this section.",
    },
    {
        "name": "chunks",
        "description": "Operations for adding, deleting and updating the Chunk-Database",
    },
    {
        "name": "models",
        "description": "All the functions that are related to the models",
    }
]

description = """
This API is part of the **KI-InnOMATiV** project and offers several functionalities for LLM usage.

<details>
<summary>This is the current status on the implementation of the methods:</summary>

||Method|Status|
|------|-------|-------|
| &#x2705; | /token | Done |
| &#x2705; | /users/me/change_password | Done |
| &#x2705; | /models | Done |
| &#x2705; | PUT /chunks/\{chunk_id\} | Done |
| &#x2705; | DELETE /chunks/\{chunk_id\} | Done |
| &#x2705; | /user_query | Done |
| &#x2705; | GET /chunks/\{chunk_id\} | Done |
| &#x2705; | GET /chunks | Done |
| &#x2705; | POST /chunks/batch | Done |
| &#x2705; | DELETE /chunks | Done |
| &#x2705; | GET /chunks/batch | Done |
| &#x2705; | DELETE /chunks/batch | Done |


</details>

<details>
<summary>Changelog</summary>

------------------------------------
0.4.1 - 11.2026
------------------------------------
- Deleted collection_name from Chunk and GET chunks\/\{chunk_id\}

------------------------------------
0.4.2 - 11.2026
------------------------------------
- Added POST chunks\/batch (batch_update) functionality
- Added DELETE \/chunks functionality
- Added DELETE \/chunks\/batch functionality

------------------------------------
0.4.3 - 11.2026
------------------------------------
- Added GET chunks\/\{chunk_id\} functionality
- Added GET chunks\/ functionality

------------------------------------
0.4.4 - 12.2026
------------------------------------
- Fixed and finalized user_query
- Made changes to SearchCriteria, added a limit
- Added role_deny to Chunk, which is an optional list that contains all the roles that are denied access to the Chunk during a user_query

</details>
"""

# FastAPI App initialisieren
app = FastAPI(title="KI-InnOMATiV LLM API",
        version="0.4.4",
        description=description,
        openapi_tags=tags_metadata)

query_handler = QueryHandler()

##################################
# Redirect to landing page
##################################

@app.get("/", include_in_schema=False)
async def docs_redirect():
    return RedirectResponse(url='/docs')

##################################
# RESPONSES
##################################

#def responses(*code: int, **description: str):
#    return {code: {"description": description}}


###################################
# Security
###################################

SECRET_KEY = os.getenv("SECRET_KEY")
ALGORITHM = os.getenv("ALGORITHM")
ACCESS_TOKEN_EXPIRE_MINUTES = 30


user_manager = UserManager()
user_db = user_manager.get_user_db()

password_hash = PasswordHash.recommended()

DUMMY_HASH = password_hash.hash("dummypassword")

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="token")

class Token(BaseModel):
    access_token: str
    token_type: str


class TokenData(BaseModel):
    username: str | None = None

class User(BaseModel):
    username: str
    email: str | None = None
    full_name: str | None = None
    disabled: bool | None = None


class UserInDB(User):
    hashed_password: str

def verify_password(plain_password, hashed_password):
    return password_hash.verify(plain_password, hashed_password)


def get_password_hash(password):
    return password_hash.hash(password)


def get_user(db, username: str):
    if username in db:
        user_dict = db[username]
        return UserInDB(**user_dict)

def authenticate_user(fake_db, username: str, password: str):
    user = get_user(fake_db, username)
    if not user:
        verify_password(password, DUMMY_HASH)
        return False
    if not verify_password(password, user.hashed_password):
        return False
    return user


def create_access_token(data: dict, expires_delta: timedelta | None = None):
    to_encode = data.copy()
    if expires_delta:
        expire = datetime.now(timezone.utc) + expires_delta
    else:
        expire = datetime.now(timezone.utc) + timedelta(minutes=15)
    to_encode.update({"exp": expire})
    encoded_jwt = jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)
    return encoded_jwt


async def get_current_user(token: Annotated[str, Depends(oauth2_scheme)]):
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        username = payload.get("sub")
        if username is None:
            raise credentials_exception
        token_data = TokenData(username=username)
    except InvalidTokenError:
        raise credentials_exception
    user = get_user(user_db, username=token_data.username)
    if user is None:
        raise credentials_exception
    return user


async def get_current_active_user(
    current_user: Annotated[User, Depends(get_current_user)],
):
    if current_user.disabled:
        raise HTTPException(status_code=400, detail="Inactive user")
    return current_user


@app.post("/token", tags=["users"])
async def login_for_access_token(
    form_data: Annotated[OAuth2PasswordRequestForm, Depends()],
) -> Token:
    user = authenticate_user(user_db, form_data.username, form_data.password)
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect username or password",
            headers={"WWW-Authenticate": "Bearer"},
        )
    access_token_expires = timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
    access_token = create_access_token(
        data={"sub": user.username}, expires_delta=access_token_expires
    )
    return Token(access_token=access_token, token_type="bearer")


    
@app.post("/users/me/change_password/", tags=["users"])
async def change_password(
    form_data: Annotated[NewPasswordForm, Depends()] 
):
    user = authenticate_user(user_db, form_data.username, form_data.password)
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect username or password",
            headers={"WWW-Authenticate": "Bearer"},
        )
    
    if form_data.new_password != form_data.new_password_repeat:
        raise HTTPException(status_code=400, detail="New passwords do not match")
    else:
        new_hash = get_password_hash(form_data.new_password)
        new_hash_rep = get_password_hash(form_data.new_password_repeat)
        user_db[form_data.username]["hashed_password"] = new_hash
        user_manager.update_user_db(user_db)
      

"""
class Item(BaseModel):
    name: str
    price: float
    in_stock: bool = True"""

#################################
# CLASSES
#################################

class Document(BaseModel):
    doc_id: int
    chunks: list[str]

class SearchCriteria(BaseModel):
    user_roles: list[str]
    source_ids: list[str] = []
 

class UserQuery(BaseModel):
    query: str
    session_id: int
    model:str = "google/gemma-4-26B-A4B-it"
    with_doc_search: bool = False
    search_criteria: SearchCriteria = None
    documents: list[Document] = None
    persona: str = None
    tracing_id:str = None

class Chunk(BaseModel):
    """
    Contains all the information for a chunk. Does not contain a Chunk-id.
    """
    text: str
    role_access: list[str]
    source_id: str = None
    role_deny: list[str] = []

class QueryResponse(BaseModel):
    query_id: str
    session_id: int
    text: str
    retrieved_chunks: list[str] = None

class CompleteChunk(BaseModel):
    """
    Contains a Chunk and Chunk-id
    """
    chunk_id: str
    chunk: Chunk

class Model(BaseModel):
    name: str 
    description: str
    max_input_tokens: int
    max_output_tokens: int
    multimodal: bool
    additional_info: str

class ChunkFilter(BaseModel):
    limit: int = 10
    source_id: list[str] = []

#################################
# QUERIES
#################################


@app.post("/user_query", tags=["queries"],
           description="Query method with an integrated document search that allows for RAG. Raises an exception if no search criteria is given but with_doc_search is true.",
           responses={200: {"description": "Returns list of complete chunks"}, 400: {"description": "Bad request. This can also be raised if with_doc_search is true but no search_criteria is given."}})
def user_query(
    user_query: UserQuery,
    current_user: Annotated[User, Depends(get_current_active_user)]
    )-> QueryResponse:
    #Error handling
    if user_query.with_doc_search and user_query.search_criteria == None:
        raise HTTPException(status_code=400, detail="Bad request: You did not specify any search criteria even though with_doc_search is true.")
    context_overflow = False
    wrong_modelname = False
    if context_overflow:
        raise HTTPException(status_code=413, detail="Context overflow: The model cannot handle the size of this request.")
    wrong_modelname = False
    if wrong_modelname:
        raise HTTPException(status_code=400, detail="The modelname is wrong")
    if user_query.persona is None:
        user_query.persona = "Du bis ein hilfsbereites Sprachmodell"
    full_response = query_handler.user_query(user_query=user_query)
    response = full_response[0]
    chunk_ids= full_response[1]
    print("Chunk_ids: ",chunk_ids)
    #query_handler.test_persona(user_query.query, user_query.model, user_query.persona)
    return {"query_id": "Dummy_id", "session_id": user_query.session_id, "text":response.model_dump_json(),"retrieved_chunks": chunk_ids}



#################################
# CHUNKS
#################################

@app.get("/chunks", tags=["chunks"], summary="Get chunks",
         description="Gets the chunks whose source ID matches an entry of `source_ids`, or all chunks if absent. The entries contain no text.",
         response_description="The matching chunks; empty if none match.",
            responses={200: {"description": "Returns an answer to the query."}, 404: {"description": "Source_id(s) not found"}})
def get_chunks(query_filter:Annotated[ChunkFilter, Query()], current_user: Annotated[User, Depends(get_current_active_user)]) -> list[CompleteChunk]:
    chunks = query_handler.get_sources(source_ids = query_filter.source_id, limit= query_filter.limit)
    if chunks is None:
        raise HTTPException(status_code=404, detail="Source_id(s) not found!")
    if chunks == {}:
        raise HTTPException(status_code=404, detail="No chunks found.")
    response = []
    for id in query_filter.source_id:
        if id in chunks:
            for chunk in chunks[id][0]:
                if chunk is not None:
                    comp_chunk = CompleteChunk(
                        chunk_id= chunk.payload["metadata"]["id"],
                        chunk = Chunk(
                            text = chunk.payload["page_content"],
                            role_access= chunk.payload["metadata"]["role_access"],
                            source_id=id
                        )
                    )
                    response.append(comp_chunk)        
    return response 


@app.delete("/chunks", tags=["chunks"], operation_id="deleteChunks", summary="Delete chunks",
            description="Deletes the chunks whose source ID matches an entry of `source_ids`, or all chunks if absent.",
            responses={200: {"description": "Successfully deleted chunks for X source_id(s)"}, 404: {"description": "Source_id(s) not found"}})
async def delete_chunks(source_ids: list[str], current_user: Annotated[User, Depends(get_current_active_user)]) -> PlainTextResponse:
    deletions = query_handler.delete_sources(source_ids)
    if deletions == 0:
        raise HTTPException(status_code=404, detail="Source_id(s) not found")
    else:
        return f"Successfully deleted chunks for {deletions} source_id(s)"


@app.post("/chunks/batch", tags=["chunks"], summary="Store chunks",
          description="Creates each chunk of the list or replaces it completely. All or nothing: if one entry is invalid or a `chunk_id` occurs twice, no chunk is stored.",
            responses={200: {"description": "Chunks successfully updated!"}, 201: {"description": "Chunks successfully created!"},
                       400: {"description": "Bad request"}})
async def update_chunks(chunks: list[CompleteChunk], current_user: Annotated[User, Depends(get_current_active_user)], response: Response) -> PlainTextResponse:
    try:
        was_updated = query_handler.batch_update_chunks(chunks)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
    if was_updated:
        response.status_code = status.HTTP_200_OK
        return "Chunks successfully updated!"
    else:    
        return "Chunks successfully created!"
 
 
@app.delete("/chunks/batch", tags=["chunks"], operation_id="deleteChunksById", summary="Delete chunks",
            description="Deletes each existing chunk of the list. Unknown IDs are skipped.",
            responses={200: {"description": "Successfully deleted"}, 404: {"description": "Chunk_id(s) not found"}})
async def batch_delete_chunks(chunk_ids: list[str], current_user: Annotated[User, Depends(get_current_active_user)]) -> PlainTextResponse:
    response = query_handler.batch_delete_chunks(chunk_ids)
    if response == []:
        raise HTTPException(status_code=404, detail="No chunks found!")
    return f"The following chunks were successfully deleted: {response}"


@app.put("/chunks/{chunk_id}", tags=["chunks"],status_code=status.HTTP_201_CREATED,
            responses={200: {"description": "Chunk with the id [chunk_id] successfully updated!"}, 201: {"description": "Chunk with the id [chunk_id] successfully created!"},
                       500: {"description": "Internal server error"}})
def update_chunk(chunk_id, chunk:Chunk, current_user: Annotated[User, Depends(get_current_active_user)], response: Response):
    try:
        was_updated = query_handler.update_chunk(chunk_id, chunk)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
    if was_updated:
        response.status_code = status.HTTP_200_OK
        return "Chunk with the id "+chunk_id+" successfully updated!"
    else:    
        return "Chunk with the id "+chunk_id+" successfully created!"


@app.get("/chunks/{chunk_id}", tags=["chunks"],
        responses={200: {"description": "Returns complete chunk"}, 404: {"description": "Chunk_id not found"}})
def get_chunk(
    chunk_id:str,
    current_user: Annotated[User, Depends(get_current_active_user)] 
    )-> CompleteChunk:
    response = query_handler.get_chunk(chunk_id=chunk_id) #collection_name=collection_name,
    if response is None:
            raise HTTPException(status_code=404, detail="Chunk not found.")
    comp_chunk = CompleteChunk(
        chunk_id= response.payload["metadata"]["id"],
        chunk = Chunk(
            text = response.payload["page_content"],
            role_access= response.payload["metadata"]["role_access"],
            source_id= response.payload["metadata"]["source_id"],
            role_deny= response.payload["metadata"]["role_deny"]
        )
    )
    #text = response.payload["page_content"]
    #role_access = response.payload["metadata"]["role_access"]
    #source_id = response.payload["metadata"]["source_id"]
    #collection_name = collection_name
    return comp_chunk # {"chunk_id": chunk_id, "chunk": {"text":text,"role_access":role_access,"source_id":source_id}} #"collection_name":collection_name}



@app.delete("/chunks/{chunk_id}", tags=["chunks"],
            responses={200: {"description": "Successfully deleted"}, 404: {"description": "Chunk_id not found"}})
def delete_chunk(chunk_id:str, current_user: Annotated[User, Depends(get_current_active_user)]):
    was_deleted = query_handler.delete_chunk(chunk_id)
    if was_deleted is False or was_deleted is None:
        raise HTTPException(status_code=404, detail="Chunk not found.")
    return "Chunk with the id "+chunk_id+" successfully deleted!"


#################################
# MODELS
#################################


@app.get("/models", tags=["models"])
async def models(
    current_user: Annotated[User, Depends(get_current_active_user)]
    )-> list[Model]:
    models = query_handler.get_models()
    return models

