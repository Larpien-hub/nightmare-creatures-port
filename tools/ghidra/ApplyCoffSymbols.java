// ApplyCoffSymbols.java - Ghidra script: give functions and globals the developers' own names.
//
// Input: the TSV written by tools/inventory/coffsyms.py (address, section, class, type, name),
// i.e. the COFF debug symbol table Kalisto left inside NC.EXE.
//   * functions: rename the function at that address (create it if Ghidra missed it)
//   * data:      put a label on that address
// Decorations are removed for readability: "@name@8" (fastcall) and "_name@8" / "_name"
// (stdcall / cdecl) become "name". C++ names ("?Name@@...") are left as they are so that
// Ghidra's Microsoft demangler can decode them during analysis.
//@category Study

import ghidra.app.script.GhidraScript;
import ghidra.program.model.address.Address;
import ghidra.program.model.listing.Function;
import ghidra.program.model.symbol.SourceType;
import ghidra.program.model.symbol.SymbolTable;
import ghidra.util.exception.DuplicateNameException;

import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Paths;
import java.util.List;

public class ApplyCoffSymbols extends GhidraScript {

    static String clean(String n) {
        if (n.startsWith("?")) {
            return n;
        }
        if (n.startsWith("@") || n.startsWith("_")) {
            n = n.substring(1);
        }
        int at = n.lastIndexOf('@');
        if (at > 0 && n.substring(at + 1).matches("\\d+")) {
            n = n.substring(0, at);
        }
        return n;
    }

    @Override
    protected void run() throws Exception {
        List<String> lines = Files.readAllLines(Paths.get(getScriptArgs()[0]), StandardCharsets.UTF_8);
        SymbolTable st = currentProgram.getSymbolTable();
        int funcs = 0, created = 0, labels = 0, skipped = 0;
        for (String line : lines.subList(1, lines.size())) {
            String[] f = line.split("\t", -1);
            if (f.length < 5 || f[0].isEmpty()) {
                skipped++;
                continue;
            }
            String cls = f[2], type = f[3], raw = f[4];
            if (cls.equals("file") || cls.equals("label") || cls.equals("section") || raw.startsWith(".") || raw.startsWith("$")) {
                skipped++;
                continue;
            }
            Address a = toAddr(Long.parseLong(f[0].substring(2), 16));
            if (currentProgram.getMemory().getBlock(a) == null) {
                skipped++;
                continue;
            }
            String name = clean(raw);
            if (name.isEmpty()) {
                skipped++;
                continue;
            }
            try {
                if (type.equals("func")) {
                    Function fn = getFunctionAt(a);
                    if (fn == null) {
                        fn = createFunction(a, null);
                        if (fn != null) {
                            created++;
                        }
                    }
                    if (fn != null) {
                        try {
                            fn.setName(name, SourceType.IMPORTED);
                        } catch (DuplicateNameException e) {
                            fn.setName(name + "_" + a, SourceType.IMPORTED);
                        }
                        funcs++;
                    } else {
                        st.createLabel(a, name, SourceType.IMPORTED);
                        labels++;
                    }
                } else {
                    st.createLabel(a, name, SourceType.IMPORTED);
                    labels++;
                }
            } catch (Exception e) {
                skipped++;
            }
        }
        println("ApplyCoffSymbols: " + funcs + " functions named (" + created + " newly created), "
                + labels + " data labels, " + skipped + " skipped");
    }
}
