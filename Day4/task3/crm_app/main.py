from fastapi import FastAPI, HTTPException
from pydantic import BaseModel


class Customer(BaseModel):
    id: int
    name: str
    plan: str
    email: str
    city: str


CUSTOMERS: dict[int, Customer] = {
    1: Customer(
        id=1,
        name="Priya",
        plan="Premium",
        email="priya@example.com",
        city="Chennai",
    ),
    2: Customer(
        id=2,
        name="Arun",
        plan="Basic",
        email="arun@example.com",
        city="Coimbatore",
    ),
    3: Customer(
        id=3,
        name="Rahul",
        plan="Standard",
        email="rahul@example.com",
        city="Bengaluru",
    ),
    4: Customer(
        id=4,
        name="Meera",
        plan="Premium",
        email="meera@example.com",
        city="Hyderabad",
    ),
    5: Customer(
        id=5,
        name="Karthik",
        plan="Basic",
        email="karthik@example.com",
        city="Madurai",
    ),
}

app = FastAPI(title="Mock CRM")


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/customers/{customer_id}", response_model=Customer)
def get_customer(customer_id: int) -> Customer:
    customer = CUSTOMERS.get(customer_id)
    if customer is None:
        raise HTTPException(status_code=404, detail="Customer not found")
    return customer
