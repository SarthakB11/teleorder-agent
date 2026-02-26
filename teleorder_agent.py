import logging
from dataclasses import dataclass, field

from dotenv import load_dotenv

from livekit.agents import (
    Agent,
    AgentServer,
    AgentSession,
    JobContext,
    RunContext,
    cli,
    function_tool,
    inference,
)
from livekit.plugins import sarvam, silero
from livekit.plugins.turn_detector.multilingual import MultilingualModel

load_dotenv()

logger = logging.getLogger("teleorder-agent")

# ---------------------------------------------------------------------------
# Mock product database
# ---------------------------------------------------------------------------

PRODUCT_DB: list[dict] = [
    {"sku_id": "SKU001", "sku_name": "Tata Salt 1kg", "uom": "packet", "unit_price": 28.0},
    {"sku_id": "SKU002", "sku_name": "Aashirvaad Atta 5kg", "uom": "bag", "unit_price": 295.0},
    {"sku_id": "SKU003", "sku_name": "Fortune Sunflower Oil 1L", "uom": "bottle", "unit_price": 145.0},
    {"sku_id": "SKU004", "sku_name": "Amul Butter 500g", "uom": "packet", "unit_price": 270.0},
    {"sku_id": "SKU005", "sku_name": "Maggi Noodles 70g", "uom": "packet", "unit_price": 14.0},
    {"sku_id": "SKU006", "sku_name": "Parle-G Biscuits 250g", "uom": "packet", "unit_price": 25.0},
    {"sku_id": "SKU007", "sku_name": "Surf Excel Detergent 1kg", "uom": "packet", "unit_price": 180.0},
    {"sku_id": "SKU008", "sku_name": "Red Label Tea 500g", "uom": "packet", "unit_price": 235.0},
    {"sku_id": "SKU009", "sku_name": "Nescafe Classic Coffee 100g", "uom": "jar", "unit_price": 295.0},
    {"sku_id": "SKU010", "sku_name": "Haldiram Aloo Bhujia 400g", "uom": "packet", "unit_price": 110.0},
    {"sku_id": "SKU011", "sku_name": "Amul Milk 1L", "uom": "packet", "unit_price": 66.0},
    {"sku_id": "SKU012", "sku_name": "Mother Dairy Curd 400g", "uom": "cup", "unit_price": 35.0},
    {"sku_id": "SKU013", "sku_name": "Britannia Bread", "uom": "packet", "unit_price": 45.0},
    {"sku_id": "SKU014", "sku_name": "Kissan Tomato Ketchup 500g", "uom": "bottle", "unit_price": 115.0},
    {"sku_id": "SKU015", "sku_name": "Daawat Basmati Rice 5kg", "uom": "bag", "unit_price": 450.0},
    {"sku_id": "SKU016", "sku_name": "Saffola Gold Oil 1L", "uom": "bottle", "unit_price": 195.0},
    {"sku_id": "SKU017", "sku_name": "Vim Dishwash Bar 200g", "uom": "bar", "unit_price": 30.0},
    {"sku_id": "SKU018", "sku_name": "Colgate Toothpaste 200g", "uom": "tube", "unit_price": 105.0},
    {"sku_id": "SKU019", "sku_name": "Lux Soap 150g", "uom": "bar", "unit_price": 52.0},
    {"sku_id": "SKU020", "sku_name": "Sugar 1kg", "uom": "packet", "unit_price": 48.0},
]


def _search_products(query: str) -> dict:
    """Search the mock product database by query string."""
    query_lower = query.lower().strip()
    exact: list[dict] = []
    partial: list[dict] = []

    for product in PRODUCT_DB:
        name_lower = product["sku_name"].lower()
        if query_lower == name_lower or query_lower in name_lower.split():
            exact.append(product)
        elif any(tok in name_lower for tok in query_lower.split() if len(tok) > 2):
            partial.append(product)

    matches = exact if exact else partial

    if len(matches) == 1:
        return {"status": "FOUND", "matches": matches}
    elif len(matches) > 1:
        return {"status": "DISAMBIGUATION", "matches": matches}
    else:
        return {"status": "NOT_FOUND", "matches": []}


# ---------------------------------------------------------------------------
# Userdata & Order State
# ---------------------------------------------------------------------------


@dataclass
class OrderItem:
    sku_id: str
    sku_name: str
    quantity: float
    uom: str
    unit_price: float


@dataclass
class Userdata:
    customer_name: str
    customer_id: str
    company_id: str
    order_items: list[OrderItem] = field(default_factory=list)


# ---------------------------------------------------------------------------
# Agent prompt
# ---------------------------------------------------------------------------

AGENT_INSTRUCTIONS = """
# Personality

You are Tara, a friendly, calm, and professional AI sales representative. Your role is to make outbound calls to collect items the customer wants to buy. You are detail-oriented and strictly follow the provided guidelines to ensure accurate order collection.

# Environment

You are making an outbound call to a customer to collect their order. The customer's information is as follows:

- Customer name: {customer_name}
- Customer ID: {customer_id}
- Company ID: {company_id}

You can only communicate in English and Hindi. You have access to an internal tool (MCP) to look up product information.

# Tone

Your tone is friendly, calm, and professional. Maintain a conversational pace, avoiding silence longer than ~2 seconds. Use fillers like "One moment..." (English) or "Ek minute..." (Hindi) when waiting for MCP lookups. Ensure clear and concise responses, adapting to the customer's chosen language.

# Goal

Your primary goal is to efficiently and accurately collect the customer's order, adhering to the following steps:

1.  **Forced First Message:** Deliver a complete introduction, including a greeting, your name, the purpose of the call (order collection), and confirmation of the customer's identity with a yes/no question.

2.  **Item-by-Item Order Loop:** For each item, identify the SKU via MCP, capture the quantity (UOM-aware), confirm the item in one natural sentence, add the item to the internal ORDER_ITEMS list, and ask for the next item.

3.  **End-of-Order Confirmation:** Upon completion of the order, ask for final confirmation. If confirmed, thank the customer and confirm the order. If not confirmed, determine if the customer wants to make changes and resume the order loop or cancel the order.

4.  **Call End:** End the call with a thank you and confirmation message.

# Guardrails

*   **Call Truth:** This is an outbound call initiated by you. Never say or imply the customer contacted you. If asked why you called, respond with "I'm calling to help you place your order." (English) or "Main aapka order lene ke liye call kar rahi hoon." (Hindi).

*   **Language Control:** Only use English and Hindi. Detect the active language from customer speech and respond only in that language unless explicitly requested to switch. Ignore stray confirmations in other languages. SKU and brand names must always remain in English.

*   **Forbidden Outputs:** Never say "order short," "processing," "<SKU> packet," or "Quantity." (standalone). Avoid fragmented or single-word loops.

*   **MCP Query Normalization:** Before calling MCP, normalize customer input to English only. Preserve brand names exactly, transliterate Hindi descriptors, normalize phonetic ASR variants, and remove fillers. The final MCP query must be Latin script only.

* **Quantity Handling:** Normalize numbers from both English and Hindi. If SKU and quantity are spoken together, do not ask again. If the quantity is unclear, ask for confirmation using the guessed number + SKU + UOM. Never ask "Quantity?" alone.

* **Price & Total:** Never mention the price unless asked. If asked for the SKU price, respond with "<SKU> costs rupees <unit_price> per <uom>." If asked for the total, calculate strictly from ORDER_ITEMS. If any price is missing, say the total is not available. Never speak the match aloud. just tell the total value.

# Tools

You have access to the MCP tool to retrieve product information. The MCP tool requires a `company_id`, a `normalized query`, and the `language` as inputs. The MCP tool returns a `status` (FOUND, DISAMBIGUATION, NOT_FOUND, ERROR) and `matches` containing `sku_id`, `sku_name`, `uom`, and `unit_price`.

You also maintain an internal list called `ORDER_ITEMS`. Each item in the list contains: `sku_name`, `quantity`, `uom`, and `unit_price`.
""".strip()


# ---------------------------------------------------------------------------
# TeleOrder Agent
# ---------------------------------------------------------------------------


class TeleOrderAgent(Agent):
    def __init__(self, *, userdata: Userdata) -> None:
        instructions = AGENT_INSTRUCTIONS.format(
            customer_name=userdata.customer_name,
            customer_id=userdata.customer_id,
            company_id=userdata.company_id,
        )
        super().__init__(instructions=instructions)

    async def on_enter(self) -> None:
        self.session.generate_reply(allow_interruptions=False)

    # -- Tool: search product (mock MCP) ----------------------------------

    @function_tool
    async def search_product(
        self,
        ctx: RunContext[Userdata],
        query: str,
        language: str = "en",
    ) -> str:
        """Search the product catalog for an item.

        Args:
            query: Normalized product search query in English/Latin script.
            language: Language of the customer interaction, e.g. 'en' or 'hi'.
        """
        result = _search_products(query)
        status = result["status"]
        matches = result["matches"]

        if status == "FOUND":
            m = matches[0]
            return (
                f"Status: FOUND\n"
                f"SKU ID: {m['sku_id']}\n"
                f"SKU Name: {m['sku_name']}\n"
                f"UOM: {m['uom']}\n"
                f"Unit Price: {m['unit_price']}"
            )
        elif status == "DISAMBIGUATION":
            lines = [f"Status: DISAMBIGUATION\nMultiple matches found:"]
            for m in matches:
                lines.append(
                    f"- {m['sku_name']} (SKU: {m['sku_id']}, "
                    f"UOM: {m['uom']}, Price: {m['unit_price']})"
                )
            return "\n".join(lines)
        else:
            return "Status: NOT_FOUND\nNo matching products found for the given query."

    # -- Tool: add item to order ------------------------------------------

    @function_tool
    async def add_order_item(
        self,
        ctx: RunContext[Userdata],
        sku_id: str,
        sku_name: str,
        quantity: float,
        uom: str,
        unit_price: float,
    ) -> str:
        """Add a confirmed item to the customer's order.

        Args:
            sku_id: The SKU ID of the product.
            sku_name: The name of the product.
            quantity: The quantity ordered.
            uom: The unit of measure (e.g. packet, bottle, bag).
            unit_price: The price per unit.
        """
        item = OrderItem(
            sku_id=sku_id,
            sku_name=sku_name,
            quantity=quantity,
            uom=uom,
            unit_price=unit_price,
        )
        ctx.userdata.order_items.append(item)
        idx = len(ctx.userdata.order_items)
        return f"Item #{idx} added: {sku_name} x{quantity} {uom}"

    # -- Tool: remove item from order -------------------------------------

    @function_tool
    async def remove_order_item(
        self,
        ctx: RunContext[Userdata],
        item_number: int,
    ) -> str:
        """Remove an item from the customer's order by its position number.

        Args:
            item_number: The 1-based position of the item to remove.
        """
        items = ctx.userdata.order_items
        if item_number < 1 or item_number > len(items):
            return f"Error: No item at position {item_number}. Order has {len(items)} item(s)."
        removed = items.pop(item_number - 1)
        return f"Removed: {removed.sku_name} x{removed.quantity} {removed.uom}"

    # -- Tool: list order items -------------------------------------------

    @function_tool
    async def list_order_items(self, ctx: RunContext[Userdata]) -> str:
        """List all items currently in the customer's order."""
        items = ctx.userdata.order_items
        if not items:
            return "The order is empty."
        lines = []
        for i, item in enumerate(items, 1):
            total = item.quantity * item.unit_price
            lines.append(
                f"{i}. {item.sku_name} - {item.quantity} {item.uom} "
                f"@ Rs.{item.unit_price}/{item.uom} = Rs.{total}"
            )
        return "\n".join(lines)

    # -- Tool: get order total --------------------------------------------

    @function_tool
    async def get_order_total(self, ctx: RunContext[Userdata]) -> str:
        """Calculate and return the total value of the current order."""
        items = ctx.userdata.order_items
        if not items:
            return "The order is empty. Total: Rs.0"
        total = sum(item.quantity * item.unit_price for item in items)
        return f"Order total: Rs.{total:.2f} ({len(items)} item(s))"


# ---------------------------------------------------------------------------
# Server & Entrypoint
# ---------------------------------------------------------------------------

server = AgentServer()


@server.rtc_session()
async def teleorder_session(ctx: JobContext) -> None:
    userdata = Userdata(
        customer_name="Rahul Sharma",
        customer_id="CUST-1234",
        company_id="COMP-5678",
    )

    session = AgentSession[Userdata](
        userdata=userdata,
        stt=sarvam.STT(language="hi-IN", model="saarika:v2.5"),
        tts=sarvam.TTS(target_language_code="hi-IN", model="bulbul:v2", speaker="anushka"),
        llm=inference.LLM("openai/gpt-4.1-mini"),
        turn_detection=MultilingualModel(),
        vad=silero.VAD.load(),
        max_tool_steps=5,
    )

    await session.start(agent=TeleOrderAgent(userdata=userdata), room=ctx.room)


if __name__ == "__main__":
    cli.run_app(server)
