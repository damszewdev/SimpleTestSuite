package dev.simpletestsuite.mobile

import android.graphics.Bitmap
import org.opencv.android.Utils
import org.opencv.core.Core
import org.opencv.core.CvType
import org.opencv.core.Mat
import org.opencv.core.MatOfPoint2f
import org.opencv.core.Point
import org.opencv.core.Scalar
import org.opencv.core.Size
import org.opencv.imgproc.Imgproc
import org.opencv.objdetect.ArucoDetector
import org.opencv.objdetect.DetectorParameters
import org.opencv.objdetect.Objdetect
import org.opencv.objdetect.QRCodeDetector
import kotlin.math.max
import kotlin.math.roundToInt

data class OmrBubble(
    val question: Int,
    val option: Int,
    val fill: Double,
    val filled: Boolean,
    val ambiguous: Boolean
)

data class OmrPage(
    val copyCode: String?,
    val answers: Map<Int, List<Int>>,
    val bubbles: List<OmrBubble>,
    val markersFound: Int,
    val qrFound: Boolean,
    val status: String,
    val message: String,
    val studentId: String? = null,
    val group: String? = null
)

/**
 * On-device port of the desktop OpenCV reader.  Four ArUco markers map the
 * photo onto the printed millimetre grid; the QR code names the copy.
 */
object OmrReader {
    private val markerIds = intArrayOf(0, 1, 2, 3)
    private const val PX_PER_MM = 8.0
    private const val FILL_THRESHOLD = 0.32
    private const val AMBIGUOUS_THRESHOLD = 0.16

    fun readPage(
        image: Mat,
        geometry: SheetGeometry,
        pxPerMm: Double = PX_PER_MM
    ): OmrPage {
        if (image.channels() == 1) return readGrayPage(image, geometry, pxPerMm)
        val gray = Mat()
        return try {
            Imgproc.cvtColor(image, gray, Imgproc.COLOR_BGR2GRAY)
            readGrayPage(gray, geometry, pxPerMm)
        } finally {
            gray.release()
        }
    }

    private fun readGrayPage(
        gray: Mat,
        geometry: SheetGeometry,
        pxPerMm: Double = PX_PER_MM
    ): OmrPage {
        val found = detectMarkers(gray)
        if (found.size < 4) {
            return OmrPage(
                copyCode = null,
                answers = emptyMap(),
                bubbles = emptyList(),
                markersFound = found.size,
                qrFound = false,
                status = "error",
                message = "Nie widzę czterech narożnych znaczków (jest ${found.size}/4)."
            )
        }
        val matrix = homography(found, geometry, pxPerMm)
            ?: return OmrPage(
                copyCode = null,
                answers = emptyMap(),
                bubbles = emptyList(),
                markersFound = found.size,
                qrFound = false,
                status = "error",
                message = "Nie udało się wyrównać zdjęcia."
            )

        val width = (geometry.pageWidthMm * pxPerMm).roundToInt()
        val height = (geometry.pageHeightMm * pxPerMm).roundToInt()
        val warped = Mat()
        val padded = Mat()
        val binary = Mat()
        try {
            Imgproc.warpPerspective(
                gray,
                warped,
                matrix,
                Size(width.toDouble(), height.toDouble()),
                Imgproc.INTER_LINEAR,
                Core.BORDER_CONSTANT,
                Scalar(255.0)
            )
            Core.copyMakeBorder(
                warped,
                padded,
                8,
                8,
                8,
                8,
                Core.BORDER_CONSTANT,
                Scalar(255.0)
            )
            val code = decodeQr(padded) ?: decodeQr(gray)
            Imgproc.threshold(
                padded,
                binary,
                0.0,
                255.0,
                Imgproc.THRESH_BINARY_INV + Imgproc.THRESH_OTSU
            )

            val bubbles = ArrayList<OmrBubble>(geometry.bubbles.size)
            val byQuestion = HashMap<Int, MutableList<Int>>()
            for (spec in geometry.bubbles) {
                val x = spec.xMm * pxPerMm + 8.0
                val y = spec.yMm * pxPerMm + 8.0
                val radius = spec.radiusMm * pxPerMm * 0.72
                val fill = bubbleFill(binary, x, y, radius)
                val filled = fill >= FILL_THRESHOLD
                val ambiguous = !filled && fill >= AMBIGUOUS_THRESHOLD
                bubbles.add(
                    OmrBubble(
                        question = spec.question,
                        option = spec.option,
                        fill = fill,
                        filled = filled,
                        ambiguous = ambiguous
                    )
                )
                if (filled) {
                    byQuestion.getOrPut(spec.question) { mutableListOf() }.add(spec.option)
                }
            }
            val answers = (0 until geometry.questionCount).associate { index ->
                (index + 1) to (byQuestion[index]?.sorted() ?: emptyList())
            }
            val studentId = readDigits(
                binary,
                geometry.identity["student_id"],
                pxPerMm
            )
            val group = readDigits(binary, geometry.identity["group"], pxPerMm)
            return OmrPage(
                copyCode = code,
                answers = answers,
                bubbles = bubbles,
                markersFound = found.size,
                qrFound = code != null,
                status = "ok",
                message = "",
                studentId = studentId,
                group = group
            )
        } finally {
            matrix.release()
            warped.release()
            padded.release()
            binary.release()
        }
    }

    private fun detectMarkers(gray: Mat): Map<Int, Point> {
        val dictionary = Objdetect.getPredefinedDictionary(Objdetect.DICT_4X4_50)
        val params = DetectorParameters().apply {
            set_cornerRefinementMethod(Objdetect.CORNER_REFINE_SUBPIX)
        }
        val detector = ArucoDetector(dictionary, params)
        val corners = ArrayList<Mat>()
        val ids = Mat()
        val rejected = ArrayList<Mat>()
        val found = HashMap<Int, Point>()
        try {
            detector.detectMarkers(gray, corners, ids, rejected)
            if (!ids.empty()) {
                for (index in 0 until ids.total().toInt()) {
                    val id = ids.get(index, 0)?.firstOrNull()?.toInt() ?: continue
                    val points = MatOfPoint2f(corners[index]).toArray()
                    if (points.isEmpty()) continue
                    found[id] = Point(
                        points.map { it.x }.average(),
                        points.map { it.y }.average()
                    )
                }
            }
        } finally {
            corners.forEach { it.release() }
            rejected.forEach { it.release() }
            ids.release()
        }
        return found
    }

    private fun homography(
        found: Map<Int, Point>,
        geometry: SheetGeometry,
        pxPerMm: Double
    ): Mat? {
        val byId = geometry.markers.associateBy { it.id }
        val srcPoints = ArrayList<Point>(4)
        val dstPoints = ArrayList<Point>(4)
        for (id in markerIds) {
            val point = found[id] ?: return null
            val marker = byId[id] ?: return null
            srcPoints.add(point)
            dstPoints.add(Point(marker.xMm * pxPerMm, marker.yMm * pxPerMm))
        }
        val src = MatOfPoint2f().apply { fromArray(*srcPoints.toTypedArray()) }
        val dst = MatOfPoint2f().apply { fromArray(*dstPoints.toTypedArray()) }
        return try {
            Imgproc.getPerspectiveTransform(src, dst)
        } finally {
            src.release()
            dst.release()
        }
    }

    private fun decodeQr(image: Mat): String? = try {
        QRCodeDetector().detectAndDecode(image)?.trim()?.ifBlank { null }
    } catch (_: Exception) {
        null
    }

    private fun readDigits(
        binary: Mat,
        field: IdentityField?,
        pxPerMm: Double
    ): String? {
        if (field == null || field.digits <= 0) return null
        val result = StringBuilder()
        for (position in 0 until field.digits) {
            var bestDigit = ""
            var bestFill = 0.0
            for (bubble in field.bubbles) {
                if (bubble.position != position) continue
                val fill = bubbleFill(
                    binary,
                    bubble.xMm * pxPerMm + 8.0,
                    bubble.yMm * pxPerMm + 8.0,
                    bubble.radiusMm * pxPerMm * 0.72
                )
                if (fill > bestFill) {
                    bestFill = fill
                    bestDigit = bubble.digit.toString()
                }
            }
            if (bestFill >= FILL_THRESHOLD) result.append(bestDigit)
        }
        return result.toString().ifBlank { null }
    }

    private fun bubbleFill(binary: Mat, x: Double, y: Double, radius: Double): Double {
        val mask = Mat.zeros(binary.size(), CvType.CV_8UC1)
        val masked = Mat()
        try {
            Imgproc.circle(
                mask,
                Point(x, y),
                max(1, radius.roundToInt()),
                Scalar(255.0),
                -1
            )
            val total = Core.countNonZero(mask)
            if (total == 0) return 0.0
            Core.bitwise_and(binary, mask, masked)
            return Core.countNonZero(masked).toDouble() / total
        } finally {
            mask.release()
            masked.release()
        }
    }
}

object OmrImage {
    private const val MAX_DIMENSION = 2400

    fun read(bitmap: Bitmap, geometry: SheetGeometry): OmrPage {
        val longest = max(bitmap.width, bitmap.height)
        val scaled = if (longest > MAX_DIMENSION) {
            val factor = MAX_DIMENSION.toDouble() / longest
            Bitmap.createScaledBitmap(
                bitmap,
                (bitmap.width * factor).roundToInt().coerceAtLeast(1),
                (bitmap.height * factor).roundToInt().coerceAtLeast(1),
                true
            )
        } else {
            bitmap
        }
        val rgba = Mat()
        val gray = Mat()
        try {
            Utils.bitmapToMat(scaled, rgba)
            Imgproc.cvtColor(rgba, gray, Imgproc.COLOR_RGBA2GRAY)
            return OmrReader.readPage(gray, geometry)
        } finally {
            rgba.release()
            gray.release()
            if (scaled !== bitmap) scaled.recycle()
        }
    }
}
