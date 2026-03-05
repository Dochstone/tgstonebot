"""
TG STONE — FSM (Finite State Machine)
Управление состояниями пользователей в памяти.
"""

import threading
from dataclasses import dataclass, field
from enum import Enum, auto
from typing import Dict, Optional


class State(Enum):
    MAIN                 = auto()
    AWAITING_LINK        = auto()
    AWAITING_QTY         = auto()
    AWAITING_COMMENT     = auto()
    CONFIRMING           = auto()
    AWAITING_PROMO       = auto()
    ADMIN_BROADCAST      = auto()
    ADMIN_MSG            = auto()
    AWAITING_DEPOSIT_AMOUNT = auto()
    AWAITING_CART_CONFIRM   = auto()
    AWAITING_TOP_BOT_LINK   = auto()
    AWAITING_STARS_USERNAME = auto()


@dataclass
class UserContext:
    state:          State           = State.MAIN
    service_key:    Optional[str]   = None
    promo_code:     Optional[str]   = None
    temp_link:      Optional[str]   = None
    temp_qty:       Optional[str]   = None
    temp_comment:   Optional[str]   = None
    target_order_id: Optional[str]  = None
    deposit_amount: Optional[float] = None
    cart_total:     Optional[float] = None
    top_own_bot:    Optional[bool]  = None
    stars_package:  Optional[dict]  = None
    stars_username: Optional[str]   = None


class FSM:
    def __init__(self):
        self._storage: Dict[int, UserContext] = {}
        self._lock = threading.Lock()

    def get(self, user_id: int) -> UserContext:
        with self._lock:
            if user_id not in self._storage:
                self._storage[user_id] = UserContext()
            return self._storage[user_id]

    def set_state(self, user_id: int, state: State):
        self.get(user_id).state = state

    def get_state(self, user_id: int) -> State:
        return self.get(user_id).state

    def clear(self, user_id: int):
        with self._lock:
            self._storage[user_id] = UserContext()


fsm = FSM()
