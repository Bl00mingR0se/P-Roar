extern "C" int putchar(int);
void digits(unsigned long v) {
    if (v >= 10) digits(v / 10);
    putchar('0' + static_cast<int>(v % 10));
}
void show(unsigned long v) { digits(v); putchar('\n'); }
// 32-bit unsigned wrap over a byte buffer
unsigned char buffer[65536];
unsigned fnv(const unsigned char *p, int n) {
    unsigned h = 2166136261u;
    while (n--) { h ^= *p++; h *= 16777619u; }
    return h;
}
int main() {
    for (int i = 0; i < 65536; i++) buffer[i] = static_cast<unsigned char>(i * 7 + (i >> 8));
    unsigned total = 0;
    for (int round = 0; round < 1500; round++) {
        buffer[round] ^= static_cast<unsigned char>(total);
        total += fnv(buffer, 65536);
    }
    show(total);
    return 0;
}
