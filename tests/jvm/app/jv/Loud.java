package app.jv;

import app.Greeter;

public class Loud implements Greeter {
    @Override
    public String greet(String who) { return "HEY " + who; }
    public static int seven() { return 7; }
}
