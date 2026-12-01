-- statement: Toy.id_eq'
-- expect: accepted
import Toy.Statements

universe v

theorem _root_.Toy.id_eq'.solution {β : Sort v} (b : β) : id b = b := rfl
