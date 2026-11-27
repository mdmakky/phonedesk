import android.content.Context;
import android.content.pm.PackageManager;
import android.graphics.Bitmap;
import android.graphics.Canvas;
import android.graphics.drawable.Drawable;
import android.os.Looper;

import java.io.File;
import java.io.FileOutputStream;

/**
 * Runs on the phone through app_process as the adb shell user; nothing is installed.
 * Usage: Icons <output dir> <package>... Writes <package>.png for each one it can draw.
 */
public final class Icons {
    private static final int SIZE = 96;

    public static void main(String[] args) throws Exception {
        Looper.prepareMainLooper();
        Class<?> thread = Class.forName("android.app.ActivityThread");
        Object main = thread.getMethod("systemMain").invoke(null);
        Context context = (Context) thread.getMethod("getSystemContext").invoke(main);
        PackageManager packages = context.getPackageManager();
        File out = new File(args[0]);
        out.mkdirs();
        for (int i = 1; i < args.length; i++) {
            try {
                Drawable icon = packages.getApplicationIcon(args[i]);
                Bitmap bitmap = Bitmap.createBitmap(SIZE, SIZE, Bitmap.Config.ARGB_8888);
                icon.setBounds(0, 0, SIZE, SIZE);
                icon.draw(new Canvas(bitmap));
                try (FileOutputStream file = new FileOutputStream(new File(out, args[i] + ".png"))) {
                    bitmap.compress(Bitmap.CompressFormat.PNG, 100, file);
                }
            } catch (Exception e) {
                System.err.println(args[i] + ": " + e);
            }
        }
    }
}
