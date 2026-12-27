package app.main

fun helper() { println("helper " + back(4)) }
private fun secret() = 100
fun back(n: Int) = secret() + local(n)
