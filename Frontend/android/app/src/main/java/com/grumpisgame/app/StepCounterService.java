package com.grumpisgame.app;

import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.app.Service;
import android.content.Context;
import android.content.Intent;
import android.content.pm.ServiceInfo;
import android.hardware.Sensor;
import android.hardware.SensorEvent;
import android.hardware.SensorEventListener;
import android.hardware.SensorManager;
import android.os.Build;
import android.os.IBinder;
import android.util.Log;
import androidx.core.app.NotificationCompat;

public class StepCounterService extends Service implements SensorEventListener {
    static final String PREFERENCES = "step_counter";
    static final String STEPS = "source_steps_";
    static final String SOURCE = "source_id";
    static final String OWNER = "student_id";
    static final String EXPIRES = "expires_at";
    static final String UPDATE_ACTION = "com.grumpisgame.app.STEP_UPDATE";
    static final String ERROR = "error";
    static volatile boolean running = false;
    private static final String CHANNEL = "step_tracking";
    private SensorManager sensorManager;

    @Override
    public int onStartCommand(Intent intent, int flags, int startId) {
        if (running) return START_NOT_STICKY;
        createNotificationChannel();
        Notification notification = createNotification();
        try {
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.UPSIDE_DOWN_CAKE) {
                startForeground(1, notification, ServiceInfo.FOREGROUND_SERVICE_TYPE_HEALTH);
            } else {
                startForeground(1, notification);
            }
        } catch (IllegalStateException | SecurityException error) {
            reportFailure("No se pudo iniciar el servicio de pasos.", error);
            stopSelf();
            return START_NOT_STICKY;
        }

        sensorManager = (SensorManager) getSystemService(Context.SENSOR_SERVICE);
        Sensor sensor = sensorManager == null ? null : sensorManager.getDefaultSensor(Sensor.TYPE_STEP_DETECTOR);
        boolean registered;
        try {
            registered = sensor != null && sensorManager.registerListener(this, sensor, SensorManager.SENSOR_DELAY_NORMAL);
        } catch (SecurityException error) {
            reportFailure("Se ha revocado el permiso de actividad física.", error);
            stopSelf();
            return START_NOT_STICKY;
        }
        if (!registered) {
            reportFailure("No se pudo iniciar el sensor de pasos.", null);
            stopSelf();
            return START_NOT_STICKY;
        }
        running = true;
        return START_NOT_STICKY;
    }

    @Override
    public void onSensorChanged(SensorEvent event) {
        if (event.sensor.getType() != Sensor.TYPE_STEP_DETECTOR) return;
        android.content.SharedPreferences preferences = getSharedPreferences(PREFERENCES, MODE_PRIVATE);
        if (System.currentTimeMillis() >= preferences.getLong(EXPIRES, 0)) {
            stopSelf();
            return;
        }
        String source = preferences.getString(SOURCE, "");
        if (source.isEmpty()) {
            reportFailure("El contador no está vinculado a una sesión.", null);
            stopSelf();
            return;
        }
        long steps = preferences.getLong(STEPS + source, 0) + 1;
        preferences.edit().putLong(STEPS + source, steps).apply();
        sendBroadcast(new Intent(UPDATE_ACTION).setPackage(getPackageName()).putExtra(SOURCE, source).putExtra(STEPS, steps));
    }

    @Override
    public void onAccuracyChanged(Sensor sensor, int accuracy) {}

    @Override
    public void onDestroy() {
        running = false;
        if (sensorManager != null) sensorManager.unregisterListener(this);
        super.onDestroy();
    }

    @Override
    public IBinder onBind(Intent intent) {
        return null;
    }

    private void reportFailure(String message, Exception error) {
        Log.e("StepCounter", message, error);
        getSharedPreferences(PREFERENCES, MODE_PRIVATE).edit().putString(ERROR, message).apply();
    }

    private void createNotificationChannel() {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            NotificationChannel channel = new NotificationChannel(CHANNEL, "Conteo de pasos", NotificationManager.IMPORTANCE_LOW);
            getSystemService(NotificationManager.class).createNotificationChannel(channel);
        }
    }

    private Notification createNotification() {
        Intent intent = new Intent(this, MainActivity.class);
        PendingIntent openApp = PendingIntent.getActivity(this, 0, intent, PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE);
        return new NotificationCompat.Builder(this, CHANNEL)
            .setSmallIcon(android.R.drawable.ic_menu_directions)
            .setContentTitle("Grumpis cuenta tus pasos")
            .setContentText("El conteo en segundo plano está activo.")
            .setContentIntent(openApp)
            .setOngoing(true)
            .build();
    }
}
