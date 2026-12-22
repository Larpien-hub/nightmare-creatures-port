// ExportForStudy.java - Ghidra headless script: export what we need to study a program.
//
// Run by tools/ghidra/analyze.sh after Ghidra's automatic analysis. Writes into the
// folder given as the first script argument:
//   functions.tsv   every function: entry address, name, size, number of callers / callees
//   strings.tsv     every defined string and the functions that reference it
//                   (a string such as ".TEX" leads straight to the code that loads that file)
//   decompiled.c    every function decompiled to C-like pseudo code, one after another
//
// Ghidra only reads the program; nothing is written back to the analysed file.
//@category Study

import ghidra.app.decompiler.DecompInterface;
import ghidra.app.decompiler.DecompileResults;
import ghidra.app.script.GhidraScript;
import ghidra.program.model.listing.Data;
import ghidra.program.model.listing.DataIterator;
import ghidra.program.model.listing.Function;
import ghidra.program.model.listing.FunctionManager;
import ghidra.program.model.symbol.Reference;
import ghidra.program.model.symbol.ReferenceManager;

import java.io.File;
import java.io.FileOutputStream;
import java.io.OutputStreamWriter;
import java.io.PrintWriter;
import java.nio.charset.StandardCharsets;
import java.util.Set;
import java.util.TreeSet;

public class ExportForStudy extends GhidraScript {

    private static String clean(String s) {
        return s.replace("\\", "\\\\").replace("\t", "\\t").replace("\r", "\\r").replace("\n", "\\n");
    }

    private PrintWriter open(File dir, String name) throws Exception {
        return new PrintWriter(new OutputStreamWriter(new FileOutputStream(new File(dir, name)), StandardCharsets.UTF_8));
    }

    @Override
    protected void run() throws Exception {
        File out = new File(getScriptArgs()[0]);
        out.mkdirs();
        FunctionManager fm = currentProgram.getFunctionManager();
        ReferenceManager rm = currentProgram.getReferenceManager();

        try (PrintWriter pw = open(out, "functions.tsv")) {
            pw.println("entry\tname\tsize\tcallers\tcallees");
            for (Function f : fm.getFunctions(true)) {
                pw.printf("%s\t%s\t%d\t%d\t%d%n", f.getEntryPoint(), f.getName(), f.getBody().getNumAddresses(),
                        f.getCallingFunctions(monitor).size(), f.getCalledFunctions(monitor).size());
            }
        }

        try (PrintWriter pw = open(out, "strings.tsv")) {
            pw.println("address\tstring\treferenced_by");
            DataIterator it = currentProgram.getListing().getDefinedData(true);
            while (it.hasNext() && !monitor.isCancelled()) {
                Data d = it.next();
                if (!d.hasStringValue()) {
                    continue;
                }
                Set<String> users = new TreeSet<>();
                for (Reference r : rm.getReferencesTo(d.getAddress())) {
                    Function f = fm.getFunctionContaining(r.getFromAddress());
                    users.add(f == null ? r.getFromAddress().toString() : f.getName());
                }
                pw.printf("%s\t%s\t%s%n", d.getAddress(), clean(String.valueOf(d.getValue())), String.join(",", users));
            }
        }

        DecompInterface di = new DecompInterface();
        di.openProgram(currentProgram);
        int done = 0, failed = 0;
        try (PrintWriter pw = open(out, "decompiled.c")) {
            for (Function f : fm.getFunctions(true)) {
                if (monitor.isCancelled()) {
                    break;
                }
                pw.printf("// ==== %s @ %s%n", f.getName(), f.getEntryPoint());
                DecompileResults res = di.decompileFunction(f, 60, monitor);
                if (res != null && res.decompileCompleted()) {
                    pw.println(res.getDecompiledFunction().getC());
                    done++;
                } else {
                    pw.println("// (decompilation failed)\n");
                    failed++;
                }
            }
        }
        di.dispose();
        println("ExportForStudy: decompiled " + done + " functions, " + failed + " failed -> " + out);
    }
}
