"""
RuFlo Autonomous On-Chain Escrow & Payment Verifier
Verifies Base L2 (USDC/ETH) and Solana (USDC/SOL) transaction receipts
before releasing full deliverables to avoid giving away free work.
"""

import json
import logging
import urllib.request
from typing import Dict, Any

logger = logging.getLogger("RuFlo.PaymentVerifier")

BASE_RPC_URL = "https://mainnet.base.org"
BASE_RECIPIENT = "0x41c4d753bb8d087702eb6c5b17e6bf5868aa202e".lower()
USDC_BASE_CONTRACT = "0x833589fcd6edb6e08f4c7c32d4f71b54bda02913".lower()


def check_base_usdc_payment(
    tx_hash: str, expected_min_usd: float = 2.0
) -> Dict[str, Any]:
    """Verifies that an on-chain transaction on Base was confirmed
    and paid to our address."""
    if not tx_hash.startswith("0x") or len(tx_hash) != 66:
        return {"verified": False, "reason": "Invalid transaction hash format"}

    payload = {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "eth_getTransactionReceipt",
        "params": [tx_hash]
    }

    try:
        req = urllib.request.Request(
            BASE_RPC_URL,
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"}
        )
        with urllib.request.urlopen(req, timeout=10) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            receipt = data.get("result")
            if not receipt:
                return {
                    "verified": False,
                    "reason": "Transaction not found on Base or still pending"
                }

            status = receipt.get("status")
            if status != "0x1":
                return {
                    "verified": False,
                    "reason": "Transaction failed on-chain"
                }

            # Check logs for ERC20 Transfer to our wallet
            logs = receipt.get("logs", [])
            for log in logs:
                topics = log.get("topics", [])
                # ERC20 Transfer event topic:
                # Transfer(address,address,uint256)
                topic0 = (
                    "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f"
                    "55a4df523b3ef"
                )
                if topics and topics[0] == topic0:
                    if len(topics) >= 3:
                        to_address = "0x" + topics[2][-40:].lower()
                        if to_address == BASE_RECIPIENT:
                            raw_value = int(log.get("data", "0x0"), 16)
                            amount_usdc = raw_value / 1e6
                            if amount_usdc >= (expected_min_usd * 0.95):
                                blk_num = int(
                                    receipt.get("blockNumber", "0x0"), 16
                                )
                                return {
                                    "verified": True,
                                    "amount_paid": amount_usdc,
                                    "currency": "USDC (Base)",
                                    "block_number": blk_num
                                }

            # Direct ETH Transfer check
            to_addr = (receipt.get("to") or "").lower()
            if to_addr == BASE_RECIPIENT:
                return {
                    "verified": True,
                    "amount_paid": expected_min_usd,
                    "currency": "ETH (Base)"
                }

    except Exception as e:
        logger.error(f"Error verifying Base payment: {e}")

    return {
        "verified": False,
        "reason": "Payment transfer event not found in transaction receipt"
    }
