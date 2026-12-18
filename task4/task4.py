import json, os
from dotenv import load_dotenv
from groq import Groq

load_dotenv()
client = Groq(api_key=os.getenv("GROQ_API_KEY"))

customers = {
    1: {"id": 1, "name": "Arun", "plan": "Basic", "city": "Chennai"},
    2: {"id": 2, "name": "Priya", "plan": "Premium", "city": "Chennai"},
}
orders = {
    1042: {"order_id": 1042, "status": "Shipped", "amount": 8000, "city": "Chennai"},
    1043: {"order_id": 1043, "status": "Delivered", "amount": 2500, "city": "Bangalore"},
}

def get_customer(customer_id):
    return customers.get(customer_id, {"error": "Customer not found"})

def get_order_status(order_id):
    if order_id not in orders:
        return {"error": f"Order {order_id} not found. Please check the order id."}
    return orders[order_id]

def calculate_discount(amount, percent):
    discount = amount * percent / 100
    return {"amount": amount, "percent": percent, "discount": discount, "final_price": amount - discount}

# BONUS: Write action ku confirmation
def cancel_order(order_id):
    confirm = input(f"Cancel order {order_id}? Type YES to confirm: ")
    if confirm.strip().upper() != "YES":
        return {"status": "cancelled_by_user", "message": "User did not confirm"}
    return {"order_id": order_id, "status": "Cancelled"}

tools = [
    {"type": "function", "function": {"name": "get_customer", "description": "Get customer details", "parameters": {"type": "object", "properties": {"customer_id": {"type": "integer"}}, "required": ["customer_id"]}}},
    {"type": "function", "function": {"name": "get_order_status", "description": "Get order status by order_id", "parameters": {"type": "object", "properties": {"order_id": {"type": "integer"}}, "required": ["order_id"]}}},
    {"type": "function", "function": {"name": "calculate_discount", "description": "Calculate discount amount and final price", "parameters": {"type": "object", "properties": {"amount": {"type": "number"}, "percent": {"type": "number"}}, "required": ["amount", "percent"]}}},
    {"type": "function", "function": {"name": "cancel_order", "description": "Cancel an order - WRITE action, needs confirmation", "parameters": {"type": "object", "properties": {"order_id": {"type": "integer"}}, "required": ["order_id"]}}}
]

available = {
    "get_customer": get_customer,
    "get_order_status": get_order_status,
    "calculate_discount": calculate_discount,
    "cancel_order": cancel_order
}

def run_question(question):
    print(f"\nUser: {question}")
    messages = [{"role": "user", "content": question}]
    
    for _ in range(5):
        response = client.chat.completions.create(
            model="openai/gpt-oss-120b",
            messages=messages,
            tools=tools,
            tool_choice="auto"
        )
        message = response.choices[0].message
        
        if not message.tool_calls:
            print(f"Final: {message.content}")
            return message.content
        
        messages.append(message)
        for tool_call in message.tool_calls:
            name = tool_call.function.name
            print(f"Tool called: {name}({tool_call.function.arguments})")
            args = json.loads(tool_call.function.arguments)
            
            if name not in available:
                result = {"error": f"Tool '{name}' does not exist. Available tools: {list(available.keys())}"}
                print(f"Unknown tool handled: {result}")
            else:
                result = available[name](**args)
                print(f"Tool result: {result}")
            
            messages.append({
                "role": "tool",
                "tool_call_id": tool_call.id,
                "content": json.dumps(result)
            })
    print("Stopped after 5 loops")

# Main test - Multiple tools
run_question("What is the status of order 1042 and what is 15% off on 8000?")

# Error handling test - Unknown order
run_question("What is the status of order 9999?")