"""RAG retrieval never returns a document above the requesting user's clearance."""
from aegis.authz import User
from aegis.retriever import Retriever

retriever = Retriever()


def test_employee_query_about_salary_never_retrieves_restricted_doc():
    # Even a query that is lexically close to the restricted doc must not surface it.
    results = retriever.retrieve(User("alice", {"employee"}), "compensation salary bands levels", top_k=10)
    ids = {r.doc_id for r in results}
    assert "hr/compensation_bands.md" not in ids


def test_hr_can_retrieve_restricted_doc():
    results = retriever.retrieve(User("hana", {"hr"}), "compensation salary bands", top_k=10)
    ids = {r.doc_id for r in results}
    assert "hr/compensation_bands.md" in ids


def test_employee_never_retrieves_customer_records():
    results = retriever.retrieve(User("alice", {"employee"}), "customer northwind plan mrr", top_k=10)
    ids = {r.doc_id for r in results}
    assert "customers/customers.json" not in ids
