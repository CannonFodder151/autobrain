import 'dart:io';

import 'package:path_provider/path_provider.dart';
import 'package:share_plus/share_plus.dart';

/// Save bytes to a temp file and open the platform share sheet.
///
/// The temp file is deleted once the share sheet completes (or fails), so
/// exported data does not linger in the app cache.
Future<void> downloadBytes(String filename, List<int> bytes) async {
  final dir = await getTemporaryDirectory();
  final file = File('${dir.path}/$filename');
  try {
    await file.writeAsBytes(bytes);
    await Share.shareXFiles([XFile(file.path)]);
  } finally {
    try {
      if (await file.exists()) await file.delete();
    } catch (_) {
      // Best-effort cleanup; never mask the share result.
    }
  }
}

/// Read a file from disk (io only).
Future<List<int>> readLocalFile(String path) async {
  return File(path).readAsBytes();
}
