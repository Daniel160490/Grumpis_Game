package com.grumpisgame.app;

import android.Manifest;
import android.content.Context;
import android.content.Intent;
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
    @PluginMethod
    public void getStatus(PluginCall call) {
        SensorManager manager = (SensorManager) getContext().getSystemService(Context.SENSOR_SERVICE);
        JSObject result = new JSObject();
        result.put("available", manager.getDefaultSensor(Sensor.TYPE_STEP_DETECTOR) != null);
        result.put("running", StepCounterService.running);
        result.put("steps", getContext().getSharedPreferences(StepCounterService.PREFERENCES, Context.MODE_PRIVATE)
            .getLong(StepCounterService.STEPS, 0));
        result.put("error", getContext().getSharedPreferences(StepCounterService.PREFERENCES, Context.MODE_PRIVATE)
            .getString(StepCounterService.ERROR, ""));
        call.resolve(result);
    }

    @PluginMethod
    public void start(PluginCall call) {
        SensorManager manager = (SensorManager) getContext().getSystemService(Context.SENSOR_SERVICE);
        if (manager.getDefaultSensor(Sensor.TYPE_STEP_DETECTOR) == null) {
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
            getContext().getSharedPreferences(StepCounterService.PREFERENCES, Context.MODE_PRIVATE)
                .edit().remove(StepCounterService.ERROR).apply();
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
