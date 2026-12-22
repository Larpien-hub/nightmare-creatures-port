// SetProgramOptions.java - set options of the imported program before Ghidra analyses it.
//
// Use it as a pre-script of tools/ghidra/analyze.sh. Each argument is one option:
//   "Option list:Option name=value"   an option of the named list ("Program Information", ...)
//   "Option name=value"               an analysis option (list "Analyzers")
//
//   bash tools/ghidra/analyze.sh work/ps1_eur/disc/fs/PSX2.EXE ps1_eur \
//        -preScript SetProgramOptions.java "Program Information:PsyQ Version=3611"
//
// Why we need it: the ghidra_psx_ldr add-on reads the Sony (Psy-Q) library version from the
// "Ps" stamps of the library modules in a PS1 program and stores it as "PsyQ Version" in the
// list "Program Information". Its "PsyQ Signatures" step then names the library routines with
// the signature set of that version. The PS1 Europe and USA programs are stamped 3.6, which the
// add-on reads as "360", a version it has no folder for (it has 3.6 sets named "3610" and
// "3611"), so they got no names. Setting the version by hand fixes that.
// Note: switching the "PsyQ Signatures" step off as an analysis option does not stop it (tried
// 2026-12-04: the add-on still ran it).
// @category Study

import ghidra.app.script.GhidraScript;
import ghidra.framework.options.Options;
import ghidra.framework.options.OptionType;

public class SetProgramOptions extends GhidraScript {
    @Override
    protected void run() throws Exception {
        for (String arg : getScriptArgs()) {
            int eq = arg.lastIndexOf('=');
            if (eq < 1) {
                printerr("SetProgramOptions: expected [LIST:]NAME=VALUE, got: " + arg);
                continue;
            }
            String key = arg.substring(0, eq).trim();
            String value = arg.substring(eq + 1).trim();
            int colon = key.indexOf(':');
            if (colon < 0) {
                setAnalysisOption(currentProgram, key, value);
                println("SetProgramOptions: Analyzers / " + key + " = " + value);
                continue;
            }
            String list = key.substring(0, colon).trim();
            String name = key.substring(colon + 1).trim();
            Options options = currentProgram.getOptions(list);
            OptionType type = options.getType(name);
            String before = options.contains(name) ? String.valueOf(options.getObject(name, null)) : "(not set)";
            if (type == OptionType.BOOLEAN_TYPE) {
                options.setBoolean(name, Boolean.parseBoolean(value));
            }
            else if (type == OptionType.INT_TYPE) {
                options.setInt(name, Integer.decode(value));
            }
            else if (type == OptionType.LONG_TYPE) {
                options.setLong(name, Long.decode(value));
            }
            else {
                options.setString(name, value);
            }
            println("SetProgramOptions: " + list + " / " + name + " = " + value + " (was " + before + ")");
        }
    }
}
