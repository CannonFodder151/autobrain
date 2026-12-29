import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

import '../lib/design_system/design_system.dart';

void main() {
  group('Design System Tokens', () {
    test('AppColors constants are defined', () {
      expect(AppColors.primary, isA<Color>());
      expect(AppColors.primaryDark, isA<Color>());
      expect(AppColors.primaryLight, isA<Color>());
      expect(AppColors.secondary, isA<Color>());
      expect(AppColors.accent, isA<Color>());
      expect(AppColors.success, isA<Color>());
      expect(AppColors.warning, isA<Color>());
      expect(AppColors.error, isA<Color>());
      expect(AppColors.info, isA<Color>());

      expect(AppColors.bgDark, isA<Color>());
      expect(AppColors.surfaceDark, isA<Color>());
      expect(AppColors.cardDark, isA<Color>());
      expect(AppColors.bgLight, isA<Color>());
      expect(AppColors.surfaceLight, isA<Color>());
      expect(AppColors.cardLight, isA<Color>());

      expect(AppColors.textPrimaryDark, isA<Color>());
      expect(AppColors.textSecondaryDark, isA<Color>());
      expect(AppColors.textPrimaryLight, isA<Color>());
      expect(AppColors.textSecondaryLight, isA<Color>());

      expect(AppColors.borderDark, isA<Color>());
      expect(AppColors.borderLight, isA<Color>());

      expect(AppColors.overlayDark, isA<Color>());
      expect(AppColors.overlayLight, isA<Color>());
    });

    test('AppSpacing constants are defined', () {
      expect(AppSpacing.xs, 4.0);
      expect(AppSpacing.sm, 8.0);
      expect(AppSpacing.md, 16.0);
      expect(AppSpacing.lg, 24.0);
      expect(AppSpacing.xl, 32.0);
      expect(AppSpacing.xxl, 48.0);

      expect(AppSpacing.insetXs, 4.0);
      expect(AppSpacing.insetSm, 8.0);
      expect(AppSpacing.insetMd, 16.0);
      expect(AppSpacing.insetLg, 24.0);
      expect(AppSpacing.insetXl, 32.0);

      expect(AppSpacing.desktopScale(16.0), 12.0);
    });

    test('AppBorderRadius constants are defined', () {
      expect(AppBorderRadius.xs, 4.0);
      expect(AppBorderRadius.sm, 8.0);
      expect(AppBorderRadius.md, 12.0);
      expect(AppBorderRadius.lg, 16.0);
      expect(AppBorderRadius.xl, 20.0);
      expect(AppBorderRadius.xxl, 24.0);
      expect(AppBorderRadius.pill, 999.0);
      expect(AppBorderRadius.circle, 9999.0);
    });

    test('AppShadows constants are defined', () {
      expect(AppShadows.card, isA<List<BoxShadow>>());
      expect(AppShadows.elevated, isA<List<BoxShadow>>());
      expect(AppShadows.modal, isA<List<BoxShadow>>());
    });

    test('AppTypography constants are defined', () {
      expect(AppTypography.displayLarge, isA<TextStyle>());
      expect(AppTypography.displayMedium, isA<TextStyle>());
      expect(AppTypography.displaySmall, isA<TextStyle>());
      expect(AppTypography.headlineLarge, isA<TextStyle>());
      expect(AppTypography.headlineMedium, isA<TextStyle>());
      expect(AppTypography.headlineSmall, isA<TextStyle>());
      expect(AppTypography.titleLarge, isA<TextStyle>());
      expect(AppTypography.titleMedium, isA<TextStyle>());
      expect(AppTypography.titleSmall, isA<TextStyle>());
      expect(AppTypography.bodyLarge, isA<TextStyle>());
      expect(AppTypography.bodyMedium, isA<TextStyle>());
      expect(AppTypography.bodySmall, isA<TextStyle>());
      expect(AppTypography.labelLarge, isA<TextStyle>());
      expect(AppTypography.labelMedium, isA<TextStyle>());
      expect(AppTypography.labelSmall, isA<TextStyle>());
    });

    test('AppElevation constants are defined', () {
      expect(AppElevation.level0, 0.0);
      expect(AppElevation.level1, 1.0);
      expect(AppElevation.level2, 3.0);
      expect(AppElevation.level3, 6.0);
      expect(AppElevation.level4, 8.0);
      expect(AppElevation.level5, 12.0);
    });

    test('AppAnimation constants are defined', () {
      expect(AppAnimation.fast, const Duration(milliseconds: 150));
      expect(AppAnimation.medium, const Duration(milliseconds: 250));
      expect(AppAnimation.slow, const Duration(milliseconds: 350));

      expect(AppAnimation.standard, Curves.easeInOut);
      expect(AppAnimation.emphasized, Curves.easeOutCubic);
      expect(AppAnimation.decelerated, Curves.easeOut);
    });

    test('AppBreakpoints constants are defined', () {
      expect(AppBreakpoints.mobile, 600.0);
      expect(AppBreakpoints.tablet, 900.0);
      expect(AppBreakpoints.desktop, 1100.0);
      expect(AppBreakpoints.wideDesktop, 1400.0);
      expect(AppBreakpoints.ultraWide, 1920.0);
    });
  });

  group('Responsive Utilities', () {
    test('ResponsiveBreakpoints constants', () {
      expect(ResponsiveBreakpoints.mobile, 600.0);
      expect(ResponsiveBreakpoints.tablet, 900.0);
      expect(ResponsiveBreakpoints.desktop, 1100.0);
      expect(ResponsiveBreakpoints.wideDesktop, 1400.0);
      expect(ResponsiveBreakpoints.ultraWide, 1920.0);
    });

    test('ResponsiveSpacing constants', () {
      expect(ResponsiveSpacing.xs, 4.0);
      expect(ResponsiveSpacing.sm, 8.0);
      expect(ResponsiveSpacing.md, 16.0);
      expect(ResponsiveSpacing.lg, 24.0);
      expect(ResponsiveSpacing.xl, 32.0);
      expect(ResponsiveSpacing.xxl, 48.0);
    });
  });

  group('AppThemeExtension', () {
    test('can be created', () {
      const extension = AppThemeExtension();
      expect(extension, isA<AppThemeExtension>());
    });

    test('copyWith works', () {
      const extension = AppThemeExtension();
      final copied = extension.copyWith();
      expect(copied, isA<AppThemeExtension>());
    });

    test('lerp works', () {
      const extension = AppThemeExtension();
      final lerped = extension.lerp(extension, 0.5);
      expect(lerped, isA<AppThemeExtension>());
    });
  });

  group('AppButton', () {
    testWidget('renders filled button', (tester) async {
      bool pressed = false;
      await tester.pumpWidget(
        MaterialApp(
          home: AppButton(
            onPressed: () => pressed = true,
            child: const Text('Test'),
          ),
        ),
      );

      expect(find.text('Test'), findsOneWidget);
      expect(find.byType(FilledButton), findsOneWidget);
    });

    testWidget('renders tonal button', (tester) async {
      await tester.pumpWidget(
        MaterialApp(
          home: AppButton(
            onPressed: () {},
            variant: AppButtonVariant.tonal,
            child: const Text('Test'),
          ),
        ),
      );

      expect(find.text('Test'), findsOneWidget);
    });

    testWidget('renders outlined button', (tester) async {
      await tester.pumpWidget(
        MaterialApp(
          home: AppButton(
            onPressed: () {},
            variant: AppButtonVariant.outlined,
            child: const Text('Test'),
          ),
        ),
      );

      expect(find.text('Test'), findsOneWidget);
    });

    testWidget('renders disabled button', (tester) async {
      await tester.pumpWidget(
        MaterialApp(
          home: AppButton(
            onPressed: null,
            isDisabled: true,
            child: const Text('Test'),
          ),
        ),
      );

      expect(find.text('Test'), findsOneWidget);
    });

    testWidget('renders loading button', (tester) async {
      await tester.pumpWidget(
        MaterialApp(
          home: AppButton(
            onPressed: () {},
            isLoading: true,
            child: const Text('Test'),
          ),
        ),
      );

      expect(find.byType(CircularProgressIndicator), findsOneWidget);
    });
  });

  group('AppCard', () {
    testWidget('renders elevated card', (tester) async {
      await tester.pumpWidget(
        MaterialApp(
          home: AppCard(
            child: const Text('Card Content'),
          ),
        ),
      );

      expect(find.text('Card Content'), findsOneWidget);
    });

    testWidget('renders outlined card', (tester) async {
      await tester.pumpWidget(
        MaterialApp(
          home: AppCard(
            variant: AppCardVariant.outlined,
            child: const Text('Card Content'),
          ),
        ),
      );

      expect(find.text('Card Content'), findsOneWidget);
    });

    testWidget('renders tap callback', (tester) async {
      bool tapped = false;
      await tester.pumpWidget(
        MaterialApp(
          home: AppCard(
            onTap: () => tapped = true,
            child: const Text('Card Content'),
          ),
        ),
      );

      await tester.tap(find.text('Card Content'));
      expect(tapped, true);
    });
  });

  group('AppInput', () {
    testWidget('renders filled input', (tester) async {
      await tester.pumpWidget(
        MaterialApp(
          home: AppInput(
            label: const Text('Label'),
            hint: const Text('Hint'),
          ),
        ),
      );

      expect(find.text('Label'), findsOneWidget);
      expect(find.text('Hint'), findsOneWidget);
    });

    testWidget('renders outlined input', (tester) async {
      await tester.pumpWidget(
        MaterialApp(
          home: AppInput(
            label: const Text('Label'),
            variant: AppInputVariant.outlined,
          ),
        ),
      );

      expect(find.text('Label'), findsOneWidget);
    });

    testWidget('shows error text', (tester) async {
      await tester.pumpWidget(
        MaterialApp(
          home: AppInput(
            label: const Text('Label'),
            errorText: const Text('Error message'),
          ),
        ),
      );

      expect(find.text('Error message'), findsOneWidget);
    });
  });

  group('AppChip', () {
    testWidget('renders filter chip', (tester) async {
      await tester.pumpWidget(
        MaterialApp(
          home: AppChip(
            label: const Text('Chip Label'),
            variant: AppChipVariant.filter,
          ),
        ),
      );

      expect(find.text('Chip Label'), findsOneWidget);
    });

    testWidget('renders action chip', (tester) async {
      bool pressed = false;
      await tester.pumpWidget(
        MaterialApp(
          home: AppChip(
            label: const Text('Action Chip'),
            variant: AppChipVariant.action,
            onPressed: () => pressed = true,
          ),
        ),
      );

      await tester.tap(find.text('Action Chip'));
      expect(pressed, true);
    });

    testWidget('renders choice chip', (tester) async {
      await tester.pumpWidget(
        MaterialApp(
          home: AppChip(
            label: const Text('Choice Chip'),
            variant: AppChipVariant.choice,
            isSelected: true,
          ),
        ),
      );

      expect(find.text('Choice Chip'), findsOneWidget);
    });
  });

  group('AppSnackBar', () {
    testWidget('shows info snackbar', (tester) async {
      await tester.pumpWidget(
        const MaterialApp(
          home: Scaffold(body: Center(child: Text('Test'))),
        ),
      );

      AppSnackBar.showInfo(
        context: tester.element(find.byType(Scaffold)),
        content: const Text('Info message'),
      );

      await tester.pump();
      expect(find.text('Info message'), findsOneWidget);
    });

    testWidget('shows success snackbar', (tester) async {
      await tester.pumpWidget(
        const MaterialApp(
          home: Scaffold(body: Center(child: Text('Test'))),
        ),
      );

      AppSnackBar.showSuccess(
        context: tester.element(find.byType(Scaffold)),
        content: const Text('Success message'),
      );

      await tester.pump();
      expect(find.text('Success message'), findsOneWidget);
    });

    testWidget('shows warning snackbar', (tester) async {
      await tester.pumpWidget(
        const MaterialApp(
          home: Scaffold(body: Center(child: Text('Test'))),
        ),
      );

      AppSnackBar.showWarning(
        context: tester.element(find.byType(Scaffold)),
        content: const Text('Warning message'),
      );

      await tester.pump();
      expect(find.text('Warning message'), findsOneWidget);
    });

    testWidget('shows error snackbar', (tester) async {
      await tester.pumpWidget(
        const MaterialApp(
          home: Scaffold(body: Center(child: Text('Test'))),
        ),
      );

      AppSnackBar.showError(
        context: tester.element(find.byType(Scaffold)),
        content: const Text('Error message'),
      );

      await tester.pump();
      expect(find.text('Error message'), findsOneWidget);
    });
  });

  group('AppProgressIndicator', () {
    testWidget('renders circular progress', (tester) async {
      await tester.pumpWidget(
        MaterialApp(
          home: AppProgressIndicator(value: 0.5),
        ),
      );

      expect(find.byType(CircularProgressIndicator), findsOneWidget);
    });

    testWidget('renders linear progress', (tester) async {
      await tester.pumpWidget(
        MaterialApp(
          home: AppLinearProgressIndicator(value: 0.5),
        ),
      );

      expect(find.byType(LinearProgressIndicator), findsOneWidget);
    });

    testWidget('renders progress ring', (tester) async {
      await tester.pumpWidget(
        MaterialApp(
          home: AppProgressRing(progress: 0.5),
        ),
      );

      expect(find.byType(CustomPaint), findsOneWidget);
    });
  });

  group('AppSkeleton', () {
    testWidget('renders skeleton', (tester) async {
      await tester.pumpWidget(
        MaterialApp(
          home: AppSkeleton(width: 100, height: 50),
        ),
      );

      expect(find.byType(Container), findsOneWidget);
    });

    testWidget('renders skeleton list', (tester) async {
      await tester.pumpWidget(
        MaterialApp(
          home: AppSkeletonList(itemCount: 3),
        ),
      );

      expect(find.byType(ListView), findsOneWidget);
    });

    testWidget('renders skeleton grid', (tester) async {
      await tester.pumpWidget(
        MaterialApp(
          home: AppSkeletonGrid(itemCount: 4),
        ),
      );

      expect(find.byType(GridView), findsOneWidget);
    });
  });

  group('AppLoadingOverlay', () {
    testWidget('shows overlay when loading', (tester) async {
      await tester.pumpWidget(
        MaterialApp(
          home: AppLoadingOverlay(
            isLoading: true,
            child: const Text('Content'),
            message: 'Loading...',
          ),
        ),
      );

      expect(find.text('Loading...'), findsOneWidget);
      expect(find.byType(AppProgressIndicator), findsOneWidget);
    });

    testWidget('hides overlay when not loading', (tester) async {
      await tester.pumpWidget(
        MaterialApp(
          home: AppLoadingOverlay(
            isLoading: false,
            child: const Text('Content'),
          ),
        ),
      );

      expect(find.text('Content'), findsOneWidget);
      expect(find.byType(ModalBarrier), findsNothing);
    });
  });

  group('AppEmptyState', () {
    testWidget('renders empty state', (tester) async {
      await tester.pumpWidget(
        MaterialApp(
          home: AppEmptyState(
            icon: const Icon(Icons.inbox),
            title: const Text('No items'),
            message: const Text('Add some items'),
          ),
        ),
      );

      expect(find.text('No items'), findsOneWidget);
      expect(find.text('Add some items'), findsOneWidget);
    });
  });

  group('AppErrorState', () {
    testWidget('renders error state', (tester) async {
      bool retried = false;
      await tester.pumpWidget(
        MaterialApp(
          home: AppErrorState(
            title: 'Error',
            message: 'Something went wrong',
            onRetry: () => retried = true,
          ),
        ),
      );

      expect(find.text('Error'), findsOneWidget);
      expect(find.text('Something went wrong'), findsOneWidget);
      expect(find.text('Try again'), findsOneWidget);

      await tester.tap(find.text('Try again'));
      expect(retried, true);
    });
  });

  group('AppDialog', () {
    testWidget('renders dialog with title and content', (tester) async {
      await tester.pumpWidget(
        MaterialApp(
          home: Builder(
            builder: (context) => ElevatedButton(
              onPressed: () => AppDialog.show(
                context: context,
                builder: (context) => AppDialog(
                  title: const Text('Dialog Title'),
                  content: const Text('Dialog Content'),
                  actions: [
                    AppButton(
                      onPressed: () => Navigator.pop(context),
                      child: const Text('Close'),
                    ),
                  ],
                ),
              ),
              child: const Text('Open Dialog'),
            ),
          ),
        ),
      );

      await tester.tap(find.text('Open Dialog'));
      await tester.pumpAndSettle();

      expect(find.text('Dialog Title'), findsOneWidget);
      expect(find.text('Dialog Content'), findsOneWidget);
      expect(find.text('Close'), findsOneWidget);
    });
  });

  group('AppAlertDialog', () {
    testWidget('renders alert dialog', (tester) async {
      await tester.pumpWidget(
        MaterialApp(
          home: Builder(
            builder: (context) => ElevatedButton(
              onPressed: () => AppAlertDialog.show(
                context: context,
                title: const Text('Alert'),
                content: const Text('Alert message'),
                actions: [
                  AppButton(
                    onPressed: () => Navigator.pop(context),
                    child: const Text('OK'),
                  ),
                ],
              ),
              child: const Text('Open Alert'),
            ),
          ),
        ),
      );

      await tester.tap(find.text('Open Alert'));
      await tester.pumpAndSettle();

      expect(find.text('Alert'), findsOneWidget);
      expect(find.text('Alert message'), findsOneWidget);
      expect(find.text('OK'), findsOneWidget);
    });
  });

  group('AppConfirmationDialog', () {
    testWidget('renders confirmation dialog', (tester) async {
      await tester.pumpWidget(
        MaterialApp(
          home: Builder(
            builder: (context) => ElevatedButton(
              onPressed: () => AppConfirmationDialog.show(
                context: context,
                title: const Text('Confirm'),
                message: const Text('Are you sure?'),
              ),
              child: const Text('Open Confirm'),
            ),
          ),
        ),
      );

      await tester.tap(find.text('Open Confirm'));
      await tester.pumpAndSettle();

      expect(find.text('Confirm'), findsOneWidget);
      expect(find.text('Are you sure?'), findsOneWidget);
      expect(find.text('Confirm'), findsWidgets); // confirm button
      expect(find.text('Cancel'), findsOneWidget);
    });
  });

  group('AppBottomSheet', () {
    testWidget('renders bottom sheet', (tester) async {
      await tester.pumpWidget(
        MaterialApp(
          home: Builder(
            builder: (context) => ElevatedButton(
              onPressed: () => AppBottomSheet.show(
                context: context,
                builder: (context) => AppBottomSheet(
                  title: const Text('Sheet Title'),
                  child: const Text('Sheet Content'),
                ),
              ),
              child: const Text('Open Sheet'),
            ),
          ),
        ),
      );

      await tester.tap(find.text('Open Sheet'));
      await tester.pumpAndSettle();

      expect(find.text('Sheet Title'), findsOneWidget);
      expect(find.text('Sheet Content'), findsOneWidget);
    });
  });

  group('AppTooltip', () {
    testWidget('renders tooltip', (tester) async {
      await tester.pumpWidget(
        MaterialApp(
          home: AppTooltip(
            message: 'Tooltip message',
            child: const Text('Hover me'),
          ),
        ),
      );

      expect(find.text('Hover me'), findsOneWidget);
    });

    testWidget('renders tooltip trigger', (tester) async {
      await tester.pumpWidget(
        MaterialApp(
          home: AppTooltipTrigger(
            message: 'Tooltip message',
            child: const Text('Hover me'),
          ),
        ),
      );

      expect(find.text('Hover me'), findsOneWidget);
      expect(find.byIcon(Icons.info_outline), findsOneWidget);
    });
  });

  group('Feature Flags', () {
    test('AppFeatureFlags configs are defined', () {
      expect(AppFeatureFlags.allConfigs, isNotEmpty);
      expect(AppFeatureFlags.allConfigs.length, greaterThan(20));
    });

    test('FeatureFlagConfig can be created', () {
      const config = FeatureFlagConfig(
        key: 'test_flag',
        defaultValue: true,
        description: 'Test flag',
        category: FeatureFlagCategory.experimental,
        rollout: FeatureFlagRollout.percentage50,
      );

      expect(config.key, 'test_flag');
      expect(config.defaultValue, true);
      expect(config.description, 'Test flag');
      expect(config.category, FeatureFlagCategory.experimental);
      expect(config.rollout, FeatureFlagRollout.percentage50);
    });

    test('FeatureFlagConfig rollout percentages', () {
      expect(FeatureFlagConfig(
        key: 'test',
        defaultValue: false,
        rollout: FeatureFlagRollout.off,
      ).getRolloutPercentage(), 0.0);

      expect(FeatureFlagConfig(
        key: 'test',
        defaultValue: false,
        rollout: FeatureFlagRollout.percentage100,
      ).getRolloutPercentage(), 1.0);

      expect(FeatureFlagConfig(
        key: 'test',
        defaultValue: false,
        rollout: FeatureFlagRollout.percentage50,
      ).getRolloutPercentage(), 0.5);
    });
  });
}