package com.grumpisgame.app;

import android.Manifest;
import android.content.Context;
import android.content.Intent;
import android.content.IntentFilter;
import android.content.BroadcastReceiver;
import android.hardware.Sensor;
import android.hardware.SensorManager;
import android.os.Build;
import androidx.core.content.ContextCompat;
import com.getcapacitor.JSObject;
import com.getcapacitor.PermissionState;
import com.getcapacitor.Plugin;
import com.getcapacitor.PluginCall;
import com.getcapacitor.PluginMethod;
import com.getcapacitor.annotation.CapacitorPlugin;
import com.getcapacitor.annotation.Permission;
import com.getcapacitor.annotation.PermissionCallback;

@CapacitorPlugin(name = "StepCounter", permissions = {
    @Permission(alias = "activity", strings = { Manifest.permission.ACTIVITY_RECOGNITION }),
    @Permission(alias = "notifications", strings = { Manifest.permission.POST_NOTIFICATIONS })
})
public class StepCounterPlugin extends Plugin {
    private BroadcastReceiver updates;

    @Override
    public void load() {
        updates = new BroadcastReceiver() {
            @Override
            public void onReceive(Context context, Intent intent) {
                JSObject data = new JSObject();
                data.put("sourceId", intent.getStringExtra(StepCounterService.SOURCE));
                data.put("steps", intent.getLongExtra(StepCounterService.STEPS, 0));
                notifyListeners("stepUpdate", data);
            }
        };
        ContextCompat.registerReceiver(getContext(), updates, new IntentFilter(StepCounterService.UPDATE_ACTION), ContextCompat.RECEIVER_NOT_EXPORTED);
    }

    @Override
    protected void handleOnDestroy() {
        if (updates != null) getContext().unregisterReceiver(updates);
    }

    @PluginMethod
    public void getStatus(PluginCall call) {
        SensorManager manager = (SensorManager) getContext().getSystemService(Context.SENSOR_SERVICE);
        android.content.SharedPreferences prefs = getContext().getSharedPreferences(StepCounterService.PREFERENCES, Context.MODE_PRIVATE);
        String source = prefs.getString(StepCounterService.SOURCE, "");
        JSObject result = new JSObject();
        result.put("available", manager != null && manager.getDefaultSensor(Sensor.TYPE_STEP_DETECTOR) != null);
        result.put("running", StepCounterService.running);
        result.put("steps", prefs.getLong(StepCounterService.STEPS + source, 0));
        result.put("sourceId", source);
        result.put("studentId", prefs.getInt(StepCounterService.OWNER, 0));
        result.put("error", prefs.getString(StepCounterService.ERROR, ""));
        call.resolve(result);
    }

    @PluginMethod
    public void getSource(PluginCall call) {
        String source = call.getString("sourceId");
        if (source == null || !source.matches("[0-9a-fA-F-]{36}")) {
            call.reject("Identificador de contador inválido.");
            return;
        }
        JSObject result = new JSObject();
        result.put("steps", getContext().getSharedPreferences(StepCounterService.PREFERENCES, Context.MODE_PRIVATE)
            .getLong(StepCounterService.STEPS + source, 0));
        call.resolve(result);
    }

    @PluginMethod
    public void start(PluginCall call) {
        String source = call.getString("sourceId");
        Integer studentId = call.getInt("studentId");
        Long expiresAt = call.getLong("expiresAt");
        if (source == null || !source.matches("[0-9a-fA-F-]{36}") || studentId == null || studentId <= 0 ||
            expiresAt == null || expiresAt <= System.currentTimeMillis()) {
            call.reject("Se necesita una sesión válida para activar el contador.");
            return;
        }
        android.content.SharedPreferences prefs = getContext().getSharedPreferences(StepCounterService.PREFERENCES, Context.MODE_PRIVATE);
        if (StepCounterService.running && !source.equals(prefs.getString(StepCounterService.SOURCE, ""))) {
            call.reject("Detén el contador anterior antes de activar otro.");
            return;
        }
        SensorManager manager = (SensorManager) getContext().getSystemService(Context.SENSOR_SERVICE);
        if (manager == null || manager.getDefaultSensor(Sensor.TYPE_STEP_DETECTOR) == null) {
            call.reject("Este dispositivo no dispone de un detector de pasos compatible.");
            return;
        }
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q && getPermissionState("activity") != PermissionState.GRANTED) {
            requestPermissionForAlias("activity", call, "activityPermissionResult");
            return;
        }
        requestNotificationPermission(call);
    }

    @PermissionCallback
    private void activityPermissionResult(PluginCall call) {
        if (getPermissionState("activity") != PermissionState.GRANTED) {
            call.reject("Se necesita el permiso de actividad física para contar pasos.");
            return;
        }
        requestNotificationPermission(call);
    }

    private void requestNotificationPermission(PluginCall call) {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU && getPermissionState("notifications") != PermissionState.GRANTED) {
            requestPermissionForAlias("notifications", call, "notificationPermissionResult");
            return;
        }
        startService(call);
    }

    @PermissionCallback
    private void notificationPermissionResult(PluginCall call) {
        if (getPermissionState("notifications") != PermissionState.GRANTED) {
            call.reject("Activa las notificaciones para mostrar el conteo en segundo plano.");
            return;
        }
        startService(call);
    }

    private void startService(PluginCall call) {
        try {
            Long expiresAt = call.getLong("expiresAt");
            if (expiresAt == null || expiresAt <= System.currentTimeMillis()) {
                call.reject("La sesión ha caducado.");
                return;
            }
            getContext().getSharedPreferences(StepCounterService.PREFERENCES, Context.MODE_PRIVATE)
                .edit().putString(StepCounterService.SOURCE, call.getString("sourceId"))
                .putInt(StepCounterService.OWNER, call.getInt("studentId"))
                .putLong(StepCounterService.EXPIRES, expiresAt)
                .remove(StepCounterService.ERROR).apply();
            ContextCompat.startForegroundService(getContext(), new Intent(getContext(), StepCounterService.class));
            call.resolve();
        } catch (IllegalStateException | SecurityException error) {
            call.reject("No se pudo iniciar el conteo en segundo plano.", error);
        }
    }

    @PluginMethod
    public void stop(PluginCall call) {
        getContext().stopService(new Intent(getContext(), StepCounterService.class));
        getContext().getSharedPreferences(StepCounterService.PREFERENCES, Context.MODE_PRIVATE)
            .edit().remove(StepCounterService.ERROR).apply();
        call.resolve();
    }
}
