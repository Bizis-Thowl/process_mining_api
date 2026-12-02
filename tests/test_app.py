import unittest

import sys
from pathlib import Path
from fastapi import Depends, FastAPI, Response, HTTPException, status, Query

from unittest import mock
from unittest import IsolatedAsyncioTestCase

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import app


TEST_SOURCE = "test_source"
TEST_ID_1 = "test_chunk_1"
TEST_ID_2 = "test_chunk_2"
UNKNOWN_ID = "test_unknown_id"
UNKNOWN_SOURCE = "test_unknown_source"

TEST_ROLE_1 = "test_role1"
TEST_ROLE_2 = "test_role2"

ROLE_DENY = "denying_role"


def make_chunk(text="test text", source_id=TEST_SOURCE, role_access=[TEST_ROLE_1,TEST_ROLE_2], role_deny=[]):
    return app.Chunk(text=text, role_access=role_access, source_id=source_id, role_deny=role_deny)

def make_user_query(query="Test query", with_doc_search= True,user_roles=[TEST_ROLE_1,TEST_ROLE_2]):
    return app.UserQuery(query=query,session_id=1,with_doc_search=with_doc_search,search_criteria=app.SearchCriteria(user_roles=user_roles))


class TestAppMethods(IsolatedAsyncioTestCase):

    def setUp(self):
        print("SETUP-------------------")
        self.user = mock.create_autospec(app.User, instance=True)
        self.response = mock.create_autospec(Response, instance=True)
        # Every test starts with TEST_ID_1 stored in the database
        app.update_chunk(chunk_id=TEST_ID_1, chunk=make_chunk(), current_user=self.user, response=self.response)

    def tearDown(self):
        print("TEARDOWN-------------------")
        # Remove everything the tests may have created
        for chunk_id in (TEST_ID_1, TEST_ID_2):
            try:
                app.delete_chunk(chunk_id=chunk_id, current_user=self.user)
            except HTTPException:
                pass
     #################################
    # QUERIES
    #################################
 
    def test_user_query_gets_default_persona(self):
        print("Start test_user_query_sets_default_persona")
        user_query = make_user_query(query="Test text")
        #self.assertIsNone(user_query.persona)
        #app.update_chunk(chunk_id=TEST_ID_1, chunk=make_chunk(), current_user=self.user, response=self.response)
        result = app.user_query(user_query=user_query, current_user=self.user)
 
        self.assertEqual(result["query_id"], "Dummy_id")
        self.assertEqual(result["session_id"], 1)
        self.assertIsInstance(result["text"], str)
        self.assertIn(TEST_ID_1, result["retrieved_chunks"])
        self.assertIsInstance(result["retrieved_chunks"], list)
        print("End test_user_query_sets_default_persona")
 
    def test_user_query_keeps_given_persona(self):
        print("Start test_user_query_keeps_given_persona")
        user_query = app.UserQuery(query="Hallo", session_id=2, persona="Du bist ein Pirat")
 
        result = app.user_query(user_query=user_query, current_user=self.user)
 
        self.assertEqual(user_query.persona, "Du bist ein Pirat")
        self.assertEqual(result["session_id"], 2)
        print("End test_user_query_keeps_given_persona")

    

    #################################
    # CHUNKS
    #################################

    def test_update_chunk(self):
        response = mock.create_autospec(Response, instance=True)
        chunk = make_chunk(text="changed", role_deny=[ROLE_DENY])
        response = app.update_chunk(chunk_id=TEST_ID_1,chunk=chunk,current_user=self.user,response=response)
        self.assertEqual(response,f"Chunk with the id {TEST_ID_1} successfully updated!")

    async def test_user_query_role_deny(self):
        print("Start test_user_query_role_deny")
        self.test_update_chunk()
        self.test_update_chunk_creates_new_chunk()
        #response = mock.create_autospec(Response, instance=True)
        #chunk = make_chunk(text="changed", role_deny=[ROLE_DENY])
        #app.update_chunk(chunk_id=TEST_ID_1,chunk=chunk,current_user=self.user,response=response)
        user_query = make_user_query(user_roles=[TEST_ROLE_1, ROLE_DENY])
        #app.UserQuery(query="Hallo", session_id=2, persona="Du bist ein Pirat", with_doc_search=True, search_criteria=app.SearchCriteria(user_roles=ROLE_DENY))
        result = app.user_query(user_query=user_query, current_user=self.user)
        print(result)
        self.assertNotIn(TEST_ID_1, result["retrieved_chunks"])
        self.assertIn(TEST_ID_2,result["retrieved_chunks"])
        print("End test_user_query_role_deny")

    def test_update_chunk_creates_new_chunk(self):
        print("Start test_update_chunk_creates_new_chunk")
        response = mock.create_autospec(Response, instance=True)
        result = app.update_chunk(chunk_id=TEST_ID_2, chunk=make_chunk(), current_user=self.user, response=response)
        self.assertEqual(result, f"Chunk with the id {TEST_ID_2} successfully created!")
        print("End test_update_chunk_creates_new_chunk")

    async def test_get_chunks(self):
        chunk = make_chunk() #app.Chunk(text="test text",role_access=[TEST_ROLE_1,TEST_ROLE_2],source_id=TEST_SOURCE)
        filter = app.ChunkFilter(limit=1,source_id=[TEST_SOURCE])
        response = app.get_chunks(query_filter=filter,current_user=self.user)
        self.assertEqual(response[0],app.CompleteChunk(chunk_id=TEST_ID_1,chunk=chunk))

    async def test_get_chunk(self):
        chunk = make_chunk()
        response = app.get_chunk(chunk_id=TEST_ID_1,current_user=self.user)
        self.assertEqual(response,app.CompleteChunk(chunk_id=TEST_ID_1,chunk=chunk))

    #################################
    # MODELS
    #################################

    """
    async def test_models(self):
        result = await app.models(current_user=self.user)
        self.assertIsInstance(result, list)
        for model in result:
            self.assertIsInstance(model, app.Model)"""



if __name__ == '__main__':
    unittest.TestLoader.sortTestMethodsUsing = None
    unittest.main()