package io.github.picchiiii.skydeck;

import java.io.ByteArrayOutputStream;
import java.io.DataInputStream;
import java.io.DataOutputStream;
import java.io.File;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;
import java.util.zip.GZIPInputStream;
import java.util.zip.GZIPOutputStream;

/** Pages and answers of the PC, kept on the phone so that they open while the PC is off. */
final class Store {
    /** A stored answer. */
    record Entry(String type, byte[] body) {}

    private final File folder;

    Store(File folder) {
        this.folder = folder;
        folder.mkdirs();
    }

    private File file(String path) {
        try {
            byte[] hash = MessageDigest.getInstance("SHA-256").digest(path.getBytes(StandardCharsets.UTF_8));
            StringBuilder name = new StringBuilder();
            for (byte b : hash) name.append(String.format("%02x", b));
            return new File(folder, name.toString());
        } catch (NoSuchAlgorithmException error) {
            throw new IllegalStateException(error); // Every Android has SHA-256.
        }
    }

    boolean has(String path) {
        return file(path).length() > 0;
    }

    Entry get(String path) {
        try (DataInputStream in = new DataInputStream(new GZIPInputStream(new FileInputStream(file(path))))) {
            return new Entry(in.readUTF(), readAll(in));
        } catch (IOException error) {
            file(path).delete(); // Damaged or missing; the next copy fetches it again.
            return null;
        }
    }

    /** Store an answer. Written aside and flushed first, so that not even an empty battery leaves half a file. */
    synchronized void put(String path, String type, byte[] body) throws IOException {
        File target = file(path);
        File part = new File(folder, target.getName() + ".part");
        try (FileOutputStream disk = new FileOutputStream(part)) {
            GZIPOutputStream zip = new GZIPOutputStream(disk);
            DataOutputStream out = new DataOutputStream(zip);
            out.writeUTF(type);
            out.write(body);
            out.flush();
            zip.finish();
            disk.getFD().sync();
        }
        if (!part.renameTo(target)) throw new IOException("Could not store " + path);
    }

    synchronized void clear() {
        File[] files = folder.listFiles();
        if (files != null) for (File file : files) file.delete();
    }

    static byte[] readAll(InputStream in) throws IOException {
        ByteArrayOutputStream out = new ByteArrayOutputStream();
        byte[] buffer = new byte[16384];
        for (int n; (n = in.read(buffer)) > 0; ) out.write(buffer, 0, n);
        return out.toByteArray();
    }
}
