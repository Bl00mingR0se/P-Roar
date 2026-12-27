extern "C" int putchar(int);
void digits(unsigned long v) {
    if (v >= 10) digits(v / 10);
    putchar('0' + static_cast<int>(v % 10));
}
void show(unsigned long v) { digits(v); putchar('\n'); }
// byte array writes and reads
char composite[4000000];
int main() {
    int count = 0;
    for (int round = 0; round < 8; round++) {
        for (int i = 0; i < 4000000; i++) composite[i] = 0;
        count = 0;
        for (int i = 2; i < 4000000; i++) {
            if (composite[i]) continue;
            count++;
            for (long j = static_cast<long>(i) * i; j < 4000000; j += i) composite[j] = 1;
        }
    }
    show(count);
    return 0;
}
