// Checks every Polar mixin against the real Minecraft classes of one version, without starting the game.
// A hook that names a method Minecraft doesn't have crashes the game at startup (or, with require = 0,
// silently turns the feature off). The build can't see this; this check can. build.yml and release.yml run it.
//
// java -cp asm.jar:asm-tree.jar MixinAudit.java <mod classes dir> <mixins json> <minecraft jar>...
// Prints GitHub annotations (::error / ::warning) and exits 1 when something would crash the game.
import org.objectweb.asm.ClassReader;
import org.objectweb.asm.Type;
import org.objectweb.asm.tree.*;

import java.io.*;
import java.nio.file.*;
import java.util.*;
import java.util.regex.*;
import java.util.zip.*;

public class MixinAudit {
    static final String MIXIN = "Lorg/spongepowered/asm/mixin/";
    static final Set<String> INJECTORS = Set.of(
            MIXIN + "injection/Inject;", MIXIN + "injection/Redirect;", MIXIN + "injection/ModifyArg;",
            MIXIN + "injection/ModifyArgs;", MIXIN + "injection/ModifyVariable;", MIXIN + "injection/ModifyConstant;",
            "Lcom/llamalad7/mixinextras/injector/wrapoperation/WrapOperation;",
            "Lcom/llamalad7/mixinextras/injector/v2/WrapWithCondition;",
            "Lcom/llamalad7/mixinextras/injector/ModifyExpressionValue;",
            "Lcom/llamalad7/mixinextras/injector/ModifyReturnValue;",
            "Lcom/llamalad7/mixinextras/injector/ModifyReceiver;");

    static final Map<String, byte[]> mc = new HashMap<>();
    static final Map<String, ClassNode> nodes = new HashMap<>();
    static int errors, warnings, checked;
    static String version = System.getenv().getOrDefault("MC_VERSION", "?");

    public static void main(String[] args) throws Exception {
        Path classes = Paths.get(args[0]);
        String json = Files.readString(Paths.get(args[1]));
        String pkg = match(json, "\"package\"\\s*:\\s*\"([^\"]+)\"");
        String req = match(json, "\"defaultRequire\"\\s*:\\s*(\\d+)");
        int defaultRequire = req == null ? 0 : Integer.parseInt(req);
        List<String> mixins = new ArrayList<>();
        Matcher arr = Pattern.compile("\"(mixins|client|server)\"\\s*:\\s*\\[([^\\]]*)\\]").matcher(json);
        while (arr.find()) {
            Matcher s = Pattern.compile("\"([^\"]+)\"").matcher(arr.group(2));
            while (s.find()) mixins.add(s.group(1));
        }

        // Read the mixins first, so the Minecraft jar with the most of their targets can be picked.
        Map<String, ClassNode> mixinNodes = new LinkedHashMap<>();
        Set<String> wanted = new HashSet<>();
        for (String m : mixins) {
            Path f = classes.resolve((pkg + "." + m).replace('.', '/') + ".class");
            if (!Files.exists(f)) { report(true, m, "compiled mixin class not found at " + f); continue; }
            ClassNode cn = read(Files.readAllBytes(f));
            mixinNodes.put(m, cn);
            wanted.addAll(targets(cn));
        }
        loadBestJar(Arrays.copyOfRange(args, 2, args.length), wanted);

        for (Map.Entry<String, ClassNode> e : mixinNodes.entrySet()) audit(e.getKey(), e.getValue(), defaultRequire);
        System.out.println("::notice title=" + version + "::Checked " + checked + " hooks in " + mixinNodes.size()
                + " mixins: " + errors + " would crash, " + warnings + " would switch a feature off.");
        System.exit(errors > 0 ? 1 : 0);
    }

    static void loadBestJar(String[] jars, Set<String> wanted) throws IOException {
        String best = null; int bestHits = -1;
        for (String j : jars) {
            int hits = 0;
            try (ZipFile z = new ZipFile(j)) {
                for (String t : wanted) if (z.getEntry(t + ".class") != null) hits++;
            } catch (IOException ignored) { continue; }
            if (hits > bestHits) { bestHits = hits; best = j; }
        }
        if (best == null) throw new IOException("no readable Minecraft jar");
        System.out.println("::notice title=" + version + " jar::" + best.substring(best.lastIndexOf('/') + 1) + " (" + bestHits + "/" + wanted.size() + " mixin targets)");
        try (ZipInputStream in = new ZipInputStream(new FileInputStream(best))) {
            for (ZipEntry e; (e = in.getNextEntry()) != null; )
                if (e.getName().endsWith(".class")) mc.put(e.getName().substring(0, e.getName().length() - 6), in.readAllBytes());
        }
    }

    static ClassNode read(byte[] b) { ClassNode cn = new ClassNode(); new ClassReader(b).accept(cn, 0); return cn; }

    static ClassNode mcClass(String name) {
        return nodes.computeIfAbsent(name, n -> mc.containsKey(n) ? read(mc.get(n)) : null);
    }

    static List<String> targets(ClassNode cn) {
        List<String> out = new ArrayList<>();
        AnnotationNode a = ann(cn.invisibleAnnotations, cn.visibleAnnotations, MIXIN + "Mixin;");
        if (a == null) return out;
        for (Object v : list(value(a, "value"))) out.add(((Type) v).getInternalName());
        for (Object v : list(value(a, "targets"))) out.add(((String) v).replace('.', '/'));
        return out;
    }

    static void audit(String name, ClassNode mixin, int defaultRequire) {
        List<ClassNode> targets = new ArrayList<>();
        for (String t : targets(mixin)) {
            ClassNode tc = mcClass(t);
            if (tc == null) report(true, name, "target class " + t + " doesn't exist in this Minecraft version");
            else targets.add(tc);
        }
        if (targets.isEmpty()) return;

        for (FieldNode f : mixin.fields) {
            if (has(f.visibleAnnotations, f.invisibleAnnotations, MIXIN + "Shadow;")) {
                checked++;
                for (ClassNode t : targets)
                    if (findField(t, strip(f.name, shadowPrefix(f.visibleAnnotations, f.invisibleAnnotations)), f.desc) == null)
                        report(true, name, "@Shadow field " + f.name + " " + f.desc + " isn't in " + t.name);
            }
        }
        for (MethodNode m : mixin.methods) {
            List<AnnotationNode> anns = all(m.visibleAnnotations, m.invisibleAnnotations);
            for (AnnotationNode a : anns) {
                if (a.desc.equals(MIXIN + "Shadow;") || a.desc.equals(MIXIN + "Overwrite;")) {
                    checked++;
                    String n = strip(m.name, a.desc.endsWith("Shadow;") ? shadowPrefix(m.visibleAnnotations, m.invisibleAnnotations) : "shadow$");
                    for (ClassNode t : targets)
                        if (findMethod(t, n, m.desc) == null)
                            report(true, name, (a.desc.endsWith("Shadow;") ? "@Shadow" : "@Overwrite") + " method " + n + m.desc + " isn't in " + t.name);
                } else if (a.desc.equals(MIXIN + "gen/Accessor;")) {
                    checked++;
                    String field = (String) value(a, "value");
                    if (field == null || field.isEmpty()) field = beanName(m.name);
                    Type t0 = Type.getMethodType(m.desc);
                    String fdesc = t0.getArgumentTypes().length == 1 ? t0.getArgumentTypes()[0].getDescriptor() : t0.getReturnType().getDescriptor();
                    for (ClassNode t : targets)
                        if (findField(t, field, null) == null)
                            report(true, name, "@Accessor field " + field + " (" + fdesc + ") isn't in " + t.name);
                } else if (a.desc.equals(MIXIN + "gen/Invoker;")) {
                    checked++;
                    String mn = (String) value(a, "value");
                    if (mn == null || mn.isEmpty()) mn = invokerName(m.name);
                    String desc = m.desc;
                    if (mn.equals("<init>")) desc = Type.getMethodDescriptor(Type.VOID_TYPE, Type.getArgumentTypes(m.desc));
                    for (ClassNode t : targets)
                        if (findMethod(t, mn, desc) == null)
                            report(true, name, "@Invoker method " + mn + desc + " isn't in " + t.name);
                } else if (INJECTORS.contains(a.desc)) {
                    checked++;
                    Object r = value(a, "require");
                    int require = r == null ? defaultRequire : (Integer) r;
                    if (require < 0) require = defaultRequire;
                    injector(name, m, a, targets, require > 0);
                }
            }
        }
    }

    static void injector(String mixin, MethodNode handler, AnnotationNode a, List<ClassNode> targets, boolean required) {
        String kind = a.desc.substring(a.desc.lastIndexOf('/') + 1, a.desc.length() - 1);
        List<Object> selectors = list(value(a, "method"));
        List<AnnotationNode> ats = new ArrayList<>();
        Object at = value(a, "at");
        if (at instanceof AnnotationNode) ats.add((AnnotationNode) at);
        else for (Object o : list(at)) ats.add((AnnotationNode) o);

        int found = 0;
        List<String> problems = new ArrayList<>();
        for (ClassNode t : targets) {
            for (Object sel : selectors) {
                String s = (String) sel;
                List<MethodNode> ms = select(t, s);
                if (ms.isEmpty()) { problems.add("method " + s + " isn't in " + t.name); continue; }
                for (MethodNode tm : ms) {
                    boolean ok = true;
                    for (AnnotationNode p : ats) {
                        String miss = point(tm, p);
                        if (miss != null) { ok = false; problems.add("in " + t.name + "." + tm.name + tm.desc + ": " + miss); }
                    }
                    if (ok) found++;
                }
            }
        }
        if (found == 0) {
            String msg = "@" + kind + " " + handler.name + " finds nothing to hook: " + String.join("; ", problems);
            // say where the call it looks for does happen, so the fix is a rename
            for (AnnotationNode p : ats) {
                List<String> where = new ArrayList<>();
                for (ClassNode t : targets) for (MethodNode tm : t.methods)
                    if (value(p, "target") != null && point(tm, p) == null && !"HEAD".equals(value(p, "value"))) where.add(tm.name + tm.desc);
                if (!where.isEmpty() && where.size() <= 8) msg += ". " + value(p, "target") + " is called in: " + String.join(", ", where);
            }
            report(required, mixin, required ? msg + " (the game crashes at startup)" : msg + " (require = 0, so this feature is silently off)");
        }
    }

    /** Mixin method selector: name, name(desc)ret, Lowner;name(desc)ret, with * wildcards. */
    static List<MethodNode> select(ClassNode t, String s) {
        s = s.trim();
        if (s.startsWith("L") && s.contains(";")) s = s.substring(s.indexOf(';') + 1);
        String name = s, desc = null;
        int p = s.indexOf('(');
        if (p >= 0) { name = s.substring(0, p); desc = s.substring(p); }
        else if (s.contains(":")) { name = s.substring(0, s.indexOf(':')); }
        List<MethodNode> out = new ArrayList<>();
        Pattern np = Pattern.compile(Pattern.quote(name).replace("*", "\\E.*\\Q"));
        for (MethodNode m : t.methods)
            if ((name.isEmpty() || np.matcher(m.name).matches()) && (desc == null || desc.equals(m.desc))) out.add(m);
        return out;
    }

    /** Returns why an @At point doesn't match in the target method, or null when it does. */
    static String point(MethodNode tm, AnnotationNode at) {
        String v = (String) value(at, "value");
        String target = (String) value(at, "target");
        Object ord = value(at, "ordinal");
        int ordinal = ord == null ? -1 : (Integer) ord;
        if (v == null || target == null || target.isEmpty()) return null; // HEAD, RETURN, TAIL, CONSTANT...
        Member want = Member.parse(target);
        if (want == null) return null;
        int hits = 0;
        for (AbstractInsnNode in : tm.instructions) {
            switch (v) {
                case "INVOKE": case "INVOKE_ASSIGN": case "INVOKE_STRING":
                    if (in instanceof MethodInsnNode mi && want.matches(mi.owner, mi.name, mi.desc)) hits++;
                    break;
                case "FIELD":
                    if (in instanceof FieldInsnNode fi && want.matches(fi.owner, fi.name, fi.desc)) hits++;
                    break;
                case "NEW":
                    if (in instanceof TypeInsnNode ti && ti.getOpcode() == org.objectweb.asm.Opcodes.NEW
                            && (ti.desc.equals(want.owner) || ti.desc.equals(want.name))) hits++;
                    break;
                default: return null;
            }
        }
        if (hits == 0) return "no " + v + " of " + target;
        if (ordinal >= 0 && hits <= ordinal) return "only " + hits + " " + v + " of " + target + ", ordinal " + ordinal;
        return null;
    }

    record Member(String owner, String name, String desc) {
        static Member parse(String t) {
            t = t.trim();
            String owner = null;
            if (t.startsWith("L") && t.contains(";")) { owner = t.substring(1, t.indexOf(';')); t = t.substring(t.indexOf(';') + 1); }
            else if (!t.contains("(") && !t.contains(":")) return new Member(t.replace('.', '/'), t.replace('.', '/'), null); // NEW target
            String name = t, desc = null;
            int p = t.indexOf('(');
            int c = t.indexOf(':');
            if (p >= 0) { name = t.substring(0, p); desc = t.substring(p); }
            else if (c >= 0) { name = t.substring(0, c); desc = t.substring(c + 1); }
            return new Member(owner, name, desc);
        }
        boolean matches(String o, String n, String d) {
            return (owner == null || owner.equals(o)) && name.equals(n) && (desc == null || desc.equals(d));
        }
    }

    static FieldNode findField(ClassNode c, String name, String desc) {
        for (ClassNode k = c; k != null; k = k.superName == null ? null : mcClass(k.superName))
            for (FieldNode f : k.fields) if (f.name.equals(name) && (desc == null || f.desc.equals(desc))) return f;
        return null;
    }

    static MethodNode findMethod(ClassNode c, String name, String desc) {
        Deque<ClassNode> todo = new ArrayDeque<>(List.of(c));
        Set<String> seen = new HashSet<>();
        while (!todo.isEmpty()) {
            ClassNode k = todo.pop();
            if (!seen.add(k.name)) continue;
            for (MethodNode m : k.methods) if (m.name.equals(name) && m.desc.equals(desc)) return m;
            if (k.superName != null && mcClass(k.superName) != null) todo.add(mcClass(k.superName));
            for (String i : k.interfaces) if (mcClass(i) != null) todo.add(mcClass(i));
        }
        // a method from a JDK or library superclass (Object.toString, ...) can't be checked here: assume it's fine
        for (ClassNode k = c; k != null; k = k.superName == null ? null : mcClass(k.superName))
            if (k.superName != null && mcClass(k.superName) == null && !k.superName.equals("java/lang/Object")) return new MethodNode();
        return null;
    }

    static String beanName(String m) {
        for (String p : new String[]{"get", "set", "is"})
            if (m.startsWith(p) && m.length() > p.length()) return Character.toLowerCase(m.charAt(p.length())) + m.substring(p.length() + 1);
        return m;
    }

    static String invokerName(String m) {
        for (String p : new String[]{"call", "invoke", "new", "create"})
            if (m.startsWith(p) && m.length() > p.length()) {
                if (p.equals("new") || p.equals("create")) return "<init>";
                return Character.toLowerCase(m.charAt(p.length())) + m.substring(p.length() + 1);
            }
        return m;
    }

    static String shadowPrefix(List<AnnotationNode> a, List<AnnotationNode> b) {
        AnnotationNode s = ann(a, b, MIXIN + "Shadow;");
        Object p = s == null ? null : value(s, "prefix");
        return p == null ? "shadow$" : (String) p;
    }

    static String strip(String n, String prefix) { return n.startsWith(prefix) ? n.substring(prefix.length()) : n; }

    static List<AnnotationNode> all(List<AnnotationNode> a, List<AnnotationNode> b) {
        List<AnnotationNode> out = new ArrayList<>();
        if (a != null) out.addAll(a);
        if (b != null) out.addAll(b);
        return out;
    }

    static boolean has(List<AnnotationNode> a, List<AnnotationNode> b, String d) { return ann(a, b, d) != null; }

    static AnnotationNode ann(List<AnnotationNode> a, List<AnnotationNode> b, String d) {
        for (AnnotationNode n : all(a, b)) if (n.desc.equals(d)) return n;
        return null;
    }

    static Object value(AnnotationNode a, String key) {
        if (a.values == null) return null;
        for (int i = 0; i < a.values.size(); i += 2) if (a.values.get(i).equals(key)) return a.values.get(i + 1);
        return null;
    }

    @SuppressWarnings("unchecked")
    static List<Object> list(Object o) {
        if (o == null) return List.of();
        if (o instanceof List) return (List<Object>) o;
        return List.of(o);
    }

    static String match(String s, String re) {
        Matcher m = Pattern.compile(re).matcher(s);
        return m.find() ? m.group(1) : null;
    }

    static void report(boolean error, String mixin, String msg) {
        if (error) errors++; else warnings++;
        System.out.println("::" + (error ? "error" : "warning") + " title=" + version + " " + mixin + "::" + msg.replace("\n", " "));
    }
}
