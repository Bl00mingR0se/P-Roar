extern "C" int putchar(int);
void digits(unsigned long v) {
    if (v >= 10) digits(v / 10);
    putchar('0' + static_cast<int>(v % 10));
}
void show(unsigned long v) { digits(v); putchar('\n'); }
long keys[1 << 21];
long vals[1 << 21];
int main() {
    long s = 0;
    for (int rep = 0; rep < 4; rep++) {
        for (int i = 0; i < (1 << 21); i++) keys[i] = 0;
        unsigned long x = 88172645463325252ul + rep;
        for (int i = 0; i < 1000000; i++) {
            x ^= x << 13; x ^= x >> 7; x ^= x << 17;
            long k = static_cast<long>(x >> 44) + 1;
            int h = static_cast<int>((k * 0x9E3779B1l) & ((1 << 21) - 1));
            while (keys[h] != 0 && keys[h] != k) h = (h + 1) & ((1 << 21) - 1);
            keys[h] = k; vals[h] += i & 7; s += vals[h];
        }
    }
    show(s);
    return 0;
}
