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
}
