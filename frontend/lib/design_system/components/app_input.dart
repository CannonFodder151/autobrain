import 'package:flutter/material.dart';
import '../tokens.dart';

enum AppInputVariant {
  filled,
  outlined,
  underlined,
}

class AppInput extends StatefulWidget {
  const AppInput({
    super.key,
    this.controller,
    this.focusNode,
    this.label,
    this.hint,
    this.helperText,
    this.errorText,
    this.counterText,
    this.prefixIcon,
    this.suffixIcon,
    this.prefixText,
    this.suffixText,
    this.obscureText = false,
    this.obscuringCharacter = '•',
    this.keyboardType,
    this.textInputAction,
    this.textCapitalization = TextCapitalization.none,
    this.maxLines = 1,
    this.minLines,
    this.maxLength,
    this.maxLengthEnforcement,
    this.onChanged,
    this.onSubmitted,
    this.onTap,
    this.onEditingComplete,
    this.validator,
    this.enabled = true,
    this.readOnly = false,
    this.autofocus = false,
    this.autofillHints,
    this.inputFormatters,
    this.variant = AppInputVariant.filled,
    this.semanticLabel,
    this.textAlign = TextAlign.start,
    this.textDirection,
    this.style,
    this.cursorColor,
    this.cursorWidth = 2.0,
    this.cursorHeight,
    this.cursorRadius,
    this.enableInteractiveSelection = true,
    this.selectionControls,
    this.buildCounter,
    this.scrollPadding = const EdgeInsets.all(20),
    this.scrollPhysics,
    this.scrollController,
  });

  final TextEditingController? controller;
  final FocusNode? focusNode;
  final Widget? label;
  final Widget? hint;
  final Widget? helperText;
  final Widget? errorText;
  final Widget? counterText;
  final Widget? prefixIcon;
  final Widget? suffixIcon;
  final String? prefixText;
  final String? suffixText;
  final bool obscureText;
  final String obscuringCharacter;
  final TextInputType? keyboardType;
  final TextInputAction? textInputAction;
  final TextCapitalization textCapitalization;
  final int? maxLines;
  final int? minLines;
  final int? maxLength;
  final MaxLengthEnforcement? maxLengthEnforcement;
  final ValueChanged<String>? onChanged;
  final ValueChanged<String>? onSubmitted;
  final VoidCallback? onTap;
  final VoidCallback? onEditingComplete;
  final FormFieldValidator<String>? validator;
  final bool enabled;
  final bool readOnly;
  final bool autofocus;
  final Iterable<String>? autofillHints;
  final List<TextInputFormatter>? inputFormatters;
  final AppInputVariant variant;
  final String? semanticLabel;
  final TextAlign textAlign;
  final TextDirection? textDirection;
  final TextStyle? style;
  final Color? cursorColor;
  final double cursorWidth;
  final double? cursorHeight;
  final Radius? cursorRadius;
  final bool enableInteractiveSelection;
  final TextSelectionControls? selectionControls;
  final InputCounterWidgetBuilder? buildCounter;
  final EdgeInsets scrollPadding;
  final ScrollPhysics? scrollPhysics;
  final ScrollController? scrollController;

  @override
  State<AppInput> createState() => _AppInputState();
}

class _AppInputState extends State<AppInput> {
  late FocusNode _focusNode;
  bool _isFocused = false;
  bool _obscureText = false;

  @override
  void initState() {
    super.initState();
    _focusNode = widget.focusNode ?? FocusNode();
    _focusNode.addListener(_onFocusChange);
    _obscureText = widget.obscureText;
  }

  @override
  void dispose() {
    if (widget.focusNode == null) {
      _focusNode.dispose();
    } else {
      _focusNode.removeListener(_onFocusChange);
    }
    super.dispose();
  }

  void _onFocusChange() {
    setState(() {
      _isFocused = _focusNode.hasFocus;
    });
  }

  void _toggleObscureText() {
    setState(() {
      _obscureText = !_obscureText;
    });
  }

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final isDark = theme.brightness == Brightness.dark;
    final hasError = widget.errorText != null;
    final isDisabled = !widget.enabled;

    Color fillColor;
    Color borderColor;
    Color focusedBorderColor;
    Color errorBorderColor = AppColors.error;
    Color? hoverBorderColor;

    switch (widget.variant) {
      case AppInputVariant.filled:
        fillColor = isDark ? const Color(0xFF1C212A) : const Color(0xFFF0F2F5);
        borderColor = Colors.transparent;
        focusedBorderColor = isDark ? AppColors.primary : AppColors.primaryDark;
        hoverBorderColor = isDark
            ? AppColors.primary.withOpacity(0.2)
            : AppColors.primaryDark.withOpacity(0.2);
        break;
      case AppInputVariant.outlined:
        fillColor = isDark ? AppColors.surfaceDark : AppColors.surfaceLight;
        borderColor = isDark
            ? AppColors.borderDark.withOpacity(0.3)
            : AppColors.borderLight;
        focusedBorderColor = isDark ? AppColors.primary : AppColors.primaryDark;
        hoverBorderColor = isDark
            ? AppColors.primary.withOpacity(0.5)
            : AppColors.primaryDark.withOpacity(0.5);
        break;
      case AppInputVariant.underlined:
        fillColor = Colors.transparent;
        borderColor = Colors.transparent;
        focusedBorderColor = isDark ? AppColors.primary : AppColors.primaryDark;
        hoverBorderColor = null;
        break;
    }

    final effectiveBorderColor = hasError
        ? errorBorderColor
        : (_isFocused ? focusedBorderColor : (_isFocused && hoverBorderColor != null ? hoverBorderColor : borderColor));

    final border = widget.variant == AppInputVariant.underlined
        ? UnderlineInputBorder(
            borderSide: BorderSide(
              color: effectiveBorderColor,
              width: _isFocused || hasError ? 2 : 1,
            ),
          )
        : OutlineInputBorder(
            borderRadius: BorderRadius.circular(AppBorderRadius.md),
            borderSide: BorderSide(
              color: effectiveBorderColor,
              width: _isFocused || hasError ? 2 : 1,
            ),
          );

    final enabledBorder = widget.variant == AppInputVariant.underlined
        ? UnderlineInputBorder(
            borderSide: BorderSide(
              color: hasError ? errorBorderColor : borderColor,
              width: hasError ? 2 : 1,
            ),
          )
        : OutlineInputBorder(
            borderRadius: BorderRadius.circular(AppBorderRadius.md),
            borderSide: BorderSide(
              color: hasError ? errorBorderColor : borderColor,
              width: hasError ? 2 : 1,
            ),
          );

    final focusedBorder = widget.variant == AppInputVariant.underlined
        ? UnderlineInputBorder(
            borderSide: BorderSide(
              color: focusedBorderColor,
              width: 2,
            ),
          )
        : OutlineInputBorder(
            borderRadius: BorderRadius.circular(AppBorderRadius.md),
            borderSide: BorderSide(
              color: focusedBorderColor,
              width: 2,
            ),
          );

    final errorBorder = widget.variant == AppInputVariant.underlined
        ? UnderlineInputBorder(
            borderSide: BorderSide(
              color: errorBorderColor,
              width: 2,
            ),
          )
        : OutlineInputBorder(
            borderRadius: BorderRadius.circular(AppBorderRadius.md),
            borderSide: BorderSide(
              color: errorBorderColor,
              width: 2,
            ),
          );

    final disabledBorder = widget.variant == AppInputVariant.underlined
        ? UnderlineInputBorder(
            borderSide: BorderSide(
              color: isDark
                  ? AppColors.borderDark.withOpacity(0.2)
                  : AppColors.borderLight.withOpacity(0.5),
              width: 1,
            ),
          )
        : OutlineInputBorder(
            borderRadius: BorderRadius.circular(AppBorderRadius.md),
            borderSide: BorderSide(
              color: isDark
                  ? AppColors.borderDark.withOpacity(0.2)
                  : AppColors.borderLight.withOpacity(0.5),
              width: 1,
            ),
          );

    Widget inputField = TextFormField(
      controller: widget.controller,
      focusNode: _focusNode,
      decoration: InputDecoration(
        label: widget.label,
        hint: widget.hint,
        helperText: widget.helperText is String ? widget.helperText as String : null,
        errorText: widget.errorText is String ? widget.errorText as String : null,
        counterText: widget.counterText is String ? widget.counterText as String : null,
        prefixIcon: widget.prefixIcon,
        suffixIcon: widget.obscureText
            ? IconButton(
                icon: Icon(
                  _obscureText ? Icons.visibility_off : Icons.visibility,
                  size: 20,
                  color: isDark ? AppColors.textSecondaryDark : AppColors.textSecondaryLight,
                ),
                onPressed: widget.enabled ? _toggleObscureText : null,
                tooltip: _obscureText ? 'Show password' : 'Hide password',
              )
            : widget.suffixIcon,
        prefixText: widget.prefixText,
        suffixText: widget.suffixText,
        filled: widget.variant != AppInputVariant.underlined,
        fillColor: isDisabled
            ? (isDark ? AppColors.surfaceDark : AppColors.surfaceLight).withOpacity(0.5)
            : fillColor,
        border: border,
        enabledBorder: enabledBorder,
        focusedBorder: focusedBorder,
        errorBorder: errorBorder,
        focusedErrorBorder: errorBorder,
        disabledBorder: disabledBorder,
        contentPadding: const EdgeInsets.symmetric(
          horizontal: AppSpacing.md,
          vertical: AppSpacing.sm,
        ),
        counter: widget.buildCounter != null
            ? widget.buildCounter!(context, {})
            : null,
        alignLabelWithHint: widget.maxLines != null && widget.maxLines! > 1,
      ),
      obscureText: _obscureText,
      obscuringCharacter: widget.obscuringCharacter,
      keyboardType: widget.keyboardType,
      textInputAction: widget.textInputAction,
      textCapitalization: widget.textCapitalization,
      maxLines: widget.maxLines,
      minLines: widget.minLines,
      maxLength: widget.maxLength,
      maxLengthEnforcement: widget.maxLengthEnforcement,
      onChanged: widget.onChanged,
      onFieldSubmitted: widget.onSubmitted,
      onTap: widget.onTap,
      onEditingComplete: widget.onEditingComplete,
      validator: widget.validator,
      enabled: widget.enabled,
      readOnly: widget.readOnly,
      autofocus: widget.autofocus,
      autofillHints: widget.autofillHints,
      inputFormatters: widget.inputFormatters,
      textAlign: widget.textAlign,
      textDirection: widget.textDirection,
      style: widget.style ??
          AppTypography.bodyLarge.copyWith(
            color: isDisabled
                ? (isDark ? AppColors.textSecondaryDark : AppColors.textSecondaryLight)
                : (isDark ? AppColors.textPrimaryDark : AppColors.textPrimaryLight),
          ),
      cursorColor: widget.cursorColor ?? (isDark ? AppColors.primary : AppColors.primaryDark),
      cursorWidth: widget.cursorWidth,
      cursorHeight: widget.cursorHeight,
      cursorRadius: widget.cursorRadius,
      enableInteractiveSelection: widget.enableInteractiveSelection,
      selectionControls: widget.selectionControls,
      scrollPadding: widget.scrollPadding,
      scrollPhysics: widget.scrollPhysics,
      scrollController: widget.scrollController,
    );

    if (widget.semanticLabel != null) {
      inputField = Semantics(
        label: widget.semanticLabel,
        textField: true,
        enabled: widget.enabled,
        child: inputField,
      );
    }

    return inputField;
  }
}

class AppTextArea extends StatelessWidget {
  const AppTextArea({
    super.key,
    this.controller,
    this.focusNode,
    this.label,
    this.hint,
    this.helperText,
    this.errorText,
    this.counterText,
    this.maxLines = 4,
    this.minLines = 3,
    this.maxLength,
    this.onChanged,
    this.onSubmitted,
    this.validator,
    this.enabled = true,
    this.readOnly = false,
    this.autofocus = false,
    this.variant = AppInputVariant.filled,
    this.semanticLabel,
    this.style,
  });

  final TextEditingController? controller;
  final FocusNode? focusNode;
  final Widget? label;
  final Widget? hint;
  final Widget? helperText;
  final Widget? errorText;
  final Widget? counterText;
  final int maxLines;
  final int minLines;
  final int? maxLength;
  final ValueChanged<String>? onChanged;
  final ValueChanged<String>? onSubmitted;
  final FormFieldValidator<String>? validator;
  final bool enabled;
  final bool readOnly;
  final bool autofocus;
  final AppInputVariant variant;
  final String? semanticLabel;
  final TextStyle? style;

  @override
  Widget build(BuildContext context) {
    return AppInput(
      controller: controller,
      focusNode: focusNode,
      label: label,
      hint: hint,
      helperText: helperText,
      errorText: errorText,
      counterText: counterText,
      maxLines: maxLines,
      minLines: minLines,
      maxLength: maxLength,
      onChanged: onChanged,
      onSubmitted: onSubmitted,
      validator: validator,
      enabled: enabled,
      readOnly: readOnly,
      autofocus: autofocus,
      variant: variant,
      semanticLabel: semanticLabel,
      style: style,
      keyboardType: TextInputType.multiline,
      textInputAction: TextInputAction.newline,
    );
  }
}

class AppSelectField<T> extends StatelessWidget {
  const AppSelectField({
    super.key,
    required this.items,
    this.value,
    this.label,
    this.hint,
    this.helperText,
    this.errorText,
    this.onChanged,
    this.validator,
    this.enabled = true,
    this.variant = AppInputVariant.filled,
    this.semanticLabel,
    this.itemBuilder,
  });

  final List<DropdownMenuItem<T>> items;
  final T? value;
  final Widget? label;
  final Widget? hint;
  final Widget? helperText;
  final Widget? errorText;
  final ValueChanged<T?>? onChanged;
  final FormFieldValidator<T?>? validator;
  final bool enabled;
  final AppInputVariant variant;
  final String? semanticLabel;
  final Widget Function(BuildContext, T?)? itemBuilder;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final isDark = theme.brightness == Brightness.dark;

    return DropdownButtonFormField<T>(
      value: value,
      items: items,
      onChanged: enabled ? onChanged : null,
      validator: validator,
      decoration: InputDecoration(
        label: label,
        hint: hint,
        helperText: helperText is String ? helperText as String : null,
        errorText: errorText is String ? errorText as String : null,
        filled: variant != AppInputVariant.underlined,
        fillColor: variant == AppInputVariant.filled
            ? (isDark ? const Color(0xFF1C212A) : const Color(0xFFF0F2F5))
            : (isDark ? AppColors.surfaceDark : AppColors.surfaceLight),
        border: OutlineInputBorder(
          borderRadius: BorderRadius.circular(AppBorderRadius.md),
          borderSide: BorderSide(
            color: isDark
                ? AppColors.borderDark.withOpacity(0.3)
                : AppColors.borderLight,
            ),
        ),
        enabledBorder: OutlineInputBorder(
          borderRadius: BorderRadius.circular(AppBorderRadius.md),
          borderSide: BorderSide(
            color: isDark
                ? AppColors.borderDark.withOpacity(0.3)
                : AppColors.borderLight,
          ),
        ),
        focusedBorder: OutlineInputBorder(
          borderRadius: BorderRadius.circular(AppBorderRadius.md),
          borderSide: BorderSide(
            color: isDark ? AppColors.primary : AppColors.primaryDark,
            width: 2,
          ),
        ),
        errorBorder: OutlineInputBorder(
          borderRadius: BorderRadius.circular(AppBorderRadius.md),
          borderSide: const BorderSide(color: AppColors.error, width: 2),
        ),
        contentPadding: const EdgeInsets.symmetric(
          horizontal: AppSpacing.md,
          vertical: AppSpacing.sm,
        ),
      ),
      style: AppTypography.bodyLarge.copyWith(
        color: isDark ? AppColors.textPrimaryDark : AppColors.textPrimaryLight,
      ),
      dropdownColor: isDark ? AppColors.surfaceDark : AppColors.surfaceLight,
      borderRadius: BorderRadius.circular(AppBorderRadius.md),
      isExpanded: true,
      icon: Icon(
        Icons.keyboard_arrow_down,
        color: isDark ? AppColors.textSecondaryDark : AppColors.textSecondaryLight,
      ),
      selectedItemBuilder: itemBuilder,
    );
  }
}