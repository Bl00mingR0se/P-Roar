// "in a downTo b" walks the whole progression in kotlinc's build and fails
// past 2147483647 elements; ours must fail the same way
fun holds(x: Long, a: Long, b: Long) = x in a downTo b
fun main() {
    println("before")
    println(holds(5L, 10L, 1L))
    println(holds(0L, 9223372036854775807L, 4294967296L))
    println("never")
}
