// break and continue inside when: Kotlin 1.4 and later
fun main() {
    var q = 0
    while (q < 100) {
        q += when {
            q > 50 -> break
            q % 2 == 0 -> 1
            else -> 3
        }
    }
    println(q)
    var seen = 0
    for (i in 1..20) {
        when (i % 4) {
            0 -> continue
            1 -> seen += i
            2 -> if (i > 10) break
            else -> seen += 1000
        }
        seen++
    }
    println(seen)
    // far too many values to walk: kotlinc 1.3 walks them and crashes
    println(2147483648L in 9223372036854775807L downTo 4294967296L)
    println(5 in 2147483647 downTo -2147483647 - 1)
    println(5 !in 2147483647 downTo -2147483647 - 1)
}
