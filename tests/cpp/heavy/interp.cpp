extern "C" int putchar(int);
void digits(unsigned long v) {
    if (v >= 10) digits(v / 10);
    putchar('0' + static_cast<int>(v % 10));
}
void show(unsigned long v) { digits(v); putchar('\n'); }
int code[64], arg[64];
long reg[16];
int main() {
    int n = 0;
    code[n] = 0; arg[n++] = 3; code[n] = 1; arg[n++] = 5; code[n] = 2; arg[n++] = 7; code[n] = 3; arg[n++] = 1;
    code[n] = 4; arg[n++] = 2; code[n] = 1; arg[n++] = 11; code[n] = 2; arg[n++] = 13; code[n] = 5; arg[n++] = 0;
    long acc = 0;
    int pc = 0, loops = 8000000;
    while (loops > 0) {
        int op = code[pc], a = arg[pc];
        pc++;
        switch (op) {
            case 0: reg[a] += acc & 1023; break;
            case 1: acc += reg[a] + a; break;
            case 2: acc ^= acc << 3; acc &= 0xffffffl; break;
            case 3: reg[a] = acc * 31 + reg[a]; reg[a] &= 0xfffffl; break;
            case 4: if (acc & 1) acc += reg[a]; else acc -= a; break;
            case 5: pc = 0; loops--; break;
        }
    }
    show(static_cast<unsigned long>(acc & 0xffffffffl));
    return 0;
}
