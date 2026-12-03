package dev.simpletestsuite.mobile

import android.app.Application
import android.util.Log
import org.opencv.android.OpenCVLoader

class ScannerApp : Application() {
    override fun onCreate() {
        super.onCreate()
        if (!OpenCVLoader.initLocal()) {
            Log.e("SimpleTestSuite", "OpenCV could not be loaded")
        }
    }
}
