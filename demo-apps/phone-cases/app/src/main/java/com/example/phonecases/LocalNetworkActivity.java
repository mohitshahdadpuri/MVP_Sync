package com.example.phonecases;

import android.app.Activity;
import android.net.ConnectivityManager;
import android.net.LinkProperties;
import android.net.Network;
import android.net.RouteInfo;
import android.net.nsd.NsdManager;
import android.net.nsd.NsdServiceInfo;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.widget.TextView;

import java.net.ConnectException;
import java.net.InetAddress;
import java.net.InetSocketAddress;
import java.net.Socket;
import java.net.SocketTimeoutException;

/**
 * NET-001: opens a TCP connection to the Wi-Fi router and starts an mDNS
 * search. Without ACCESS_LOCAL_NETWORK, API 37 should block both.
 * A refused connection still counts as reached: the router answered.
 */
public class LocalNetworkActivity extends Activity {

    private final Handler main = new Handler(Looper.getMainLooper());
    private NsdManager nsd;
    private NsdManager.DiscoveryListener listener;
    private volatile String nsdState = "pending";

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        TextView text = new TextView(this);
        text.setText(R.string.running);
        text.setPadding(48, 200, 48, 48);
        setContentView(text);
        startDiscovery();
        new Thread(this::checkRouter, "net-001").start();
    }

    private void startDiscovery() {
        nsd = getSystemService(NsdManager.class);
        listener = new NsdManager.DiscoveryListener() {
            @Override
            public void onStartDiscoveryFailed(String serviceType, int errorCode) {
                nsdState = "failed-" + errorCode;
            }

            @Override
            public void onStopDiscoveryFailed(String serviceType, int errorCode) {
            }

            @Override
            public void onDiscoveryStarted(String serviceType) {
                nsdState = "started";
            }

            @Override
            public void onDiscoveryStopped(String serviceType) {
            }

            @Override
            public void onServiceFound(NsdServiceInfo serviceInfo) {
            }

            @Override
            public void onServiceLost(NsdServiceInfo serviceInfo) {
            }
        };
        try {
            nsd.discoverServices("_http._tcp", NsdManager.PROTOCOL_DNS_SD, listener);
        } catch (RuntimeException e) {
            nsdState = "error-" + e.getClass().getSimpleName();
            listener = null;
        }
    }

    private void checkRouter() {
        String result;
        String detail;
        InetAddress gateway = findGateway();
        if (gateway == null) {
            result = "no-network";
            detail = "no default gateway";
        } else {
            String[] outcome = connect(gateway, 53);
            if ("timeout".equals(outcome[0])) {
                outcome = connect(gateway, 80);
            }
            result = outcome[0];
            detail = "gateway=" + gateway.getHostAddress() + "," + outcome[1];
        }
        try {
            Thread.sleep(1500);
        } catch (InterruptedException ignored) {
            Thread.currentThread().interrupt();
        }
        String finalResult = result;
        String finalDetail = detail + ",nsd=" + nsdState;
        main.post(() -> Probe.report(this, "NET-001", finalResult, finalDetail));
    }

    private InetAddress findGateway() {
        ConnectivityManager cm = getSystemService(ConnectivityManager.class);
        Network network = cm.getActiveNetwork();
        LinkProperties props = network == null ? null : cm.getLinkProperties(network);
        if (props == null) {
            return null;
        }
        for (RouteInfo route : props.getRoutes()) {
            InetAddress gw = route.getGateway();
            if (route.isDefaultRoute() && gw != null && gw.getAddress().length == 4 && !gw.isAnyLocalAddress()) {
                return gw;
            }
        }
        return null;
    }

    private static String[] connect(InetAddress host, int port) {
        try (Socket socket = new Socket()) {
            socket.connect(new InetSocketAddress(host, port), 1500);
            return new String[] {"reached", "port" + port + "=open"};
        } catch (ConnectException e) {
            String msg = String.valueOf(e.getMessage());
            if (msg.contains("EPERM") || msg.contains("EACCES") || msg.contains("Permission denied")) {
                return new String[] {"blocked", "port" + port + "=" + msg};
            }
            return new String[] {"reached", "port" + port + "=" + msg};
        } catch (SocketTimeoutException e) {
            return new String[] {"timeout", "port" + port + "=timeout"};
        } catch (SecurityException e) {
            return new String[] {"blocked", "port" + port + "=SecurityException:" + e.getMessage()};
        } catch (Exception e) {
            String msg = String.valueOf(e.getMessage());
            boolean denied = msg.contains("EPERM") || msg.contains("EACCES") || msg.contains("Permission denied");
            return new String[] {denied ? "blocked" : "error", "port" + port + "=" + e.getClass().getSimpleName() + ":" + msg};
        }
    }

    @Override
    protected void onDestroy() {
        if (listener != null) {
            try {
                nsd.stopServiceDiscovery(listener);
            } catch (RuntimeException ignored) {
                // Discovery never started.
            }
        }
        super.onDestroy();
    }
}
