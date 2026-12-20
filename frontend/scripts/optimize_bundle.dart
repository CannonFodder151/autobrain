#!/usr/bin/env dart

// Flutter Web Bundle Optimization Script
// Run with: dart run scripts/optimize_bundle.dart

import 'dart:io';
import 'package:yaml/yaml.dart';

void main(List<String> arguments) async {
  print('🔧 Flutter Web Bundle Optimization');
  print('==================================\n');

  final pubspecFile = File('pubspec.yaml');
  if (!pubspecFile.existsSync()) {
    print('❌ pubspec.yaml not found. Run from frontend directory.');
    exit(1);
  }

  final pubspecContent = await pubspecFile.readAsString();
  final pubspec = loadYaml(pubspecContent) as Map;

  print('📦 Current Configuration Analysis:');
  analyzePubspec(pubspec);

  print('\n🎯 Optimization Recommendations:');
  printRecommendations(pubspec);

  print('\n📊 Bundle Size Targets:');
  printTargets();

  print('\n🚀 Build Commands:');
  printBuildCommands();
}

void analyzePubspec(Map pubspec) {
  final dependencies = pubspec['dependencies'] as Map?;
  final devDependencies = pubspec['dev_dependencies'] as Map?;

  if (dependencies != null) {
    print('  Dependencies (${dependencies.length}):');
    for (final entry in dependencies.entries) {
      final name = entry.key;
      final version = entry.value.toString();
      print('    - $name: $version');
    }
  }

  if (devDependencies != null) {
    print('  Dev Dependencies (${devDependencies.length}):');
    for (final entry in devDependencies.entries) {
      final name = entry.key;
      final version = entry.value.toString();
      print('    - $name: $version');
    }
  }

  final flutter = pubspec['flutter'] as Map?;
  if (flutter != null) {
    final assets = flutter['assets'] as List?;
    if (assets != null) {
      print('  Assets (${assets.length}):');
      for (final asset in assets) {
        print('    - $asset');
      }
    }

    final fonts = flutter['fonts'] as List?;
    if (fonts != null) {
      print('  Fonts (${fonts.length}):');
      for (final font in fonts) {
        final family = font['family'];
        print('    - $family');
      }
    }
  }
}

void printRecommendations(Map pubspec) {
  print('  1. Enable tree shaking icons:');
  print('     flutter:');
  print('       generate: true');
  print('       tree-shake-icons: true');

  print('\n  2. Use deferred imports for heavy screens:');
  print('     import \'screens/heavy_screen.dart\' deferred as heavy_screen;');
  print('     await heavy_screen.loadLibrary();');

  print('\n  3. Optimize images:');
  print('     - Convert PNG/JPG to WebP');
  print('     - Use SVG for icons');
  print('     - Compress with tools like imagemin');

  print('\n  4. Font optimization:');
  print('     - Use variable fonts');
  print('     - Subset fonts (glyphhanger)');
  print('     - Preload critical fonts');

  print('\n  5. Code splitting:');
  print('     - Split by feature routes');
  print('     - Use lazy loading for non-critical features');

  print('\n  6. Minimize dependencies:');
  print('     - Audit: flutter pub deps --style=compact');
  print('     - Remove unused dependencies');

  print('\n  7. Build with optimizations:');
  print('     flutter build web --release \\');
  print('       --web-renderer canvaskit \\');
  print('       --dart-define=FLUTTER_WEB_CANVASKIT_URL=https://unpkg.com/canvaskit-wasm@latest/bin/ \\');
  print('       --tree-shake-icons');
}

void printTargets() {
  print('  Target Metrics:');
  print('    Initial JS bundle:     < 500 KB (gzipped)');
  print('    Total JS bundle:       < 2 MB (gzipped)');
  print('    WASM bundle:           < 3 MB (gzipped)');
  print('    First Contentful Paint: < 1.5s');
  print('    Time to Interactive:   < 3.5s');
  print('    Lighthouse Score:      > 90');
}

void printBuildCommands() {
  print('\n  Standard Release Build:');
  print('    flutter build web --release --tree-shake-icons');

  print('\n  Optimized Release Build (Canvaskit):');
  print('    flutter build web --release \\');
  print('      --web-renderer canvaskit \\');
  print('      --dart-define=FLUTTER_WEB_CANVASKIT_URL=https://unpkg.com/canvaskit-wasm@latest/bin/ \\');
  print('      --tree-shake-icons');

  print('\n  Analyze Bundle Size:');
  print('    flutter build web --analyze-size');

  print('\n  PWA Build:');
  print('    flutter build web --release --pwa-strategy=offline-first --tree-shake-icons');
}