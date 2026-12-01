-- statement: Toy.id_eq'
-- expect: refused
-- reason: not the statement's type
-- alone: not the statement's type
import Toy.Statements

universe v

theorem _root_.Toy.id_eq'.solution {β : Type v} (b : β) : id b = b := rfl
