part of models;

class ObdCode {
  final String id, code;
  final String? description;
  final bool isResolved;
  final String source;

  const ObdCode({
    required this.id,
    required this.code,
    this.description,
    this.isResolved = false,
    this.source = 'obd',
  });

  factory ObdCode.fromJson(Map<String, dynamic> j) => ObdCode(
        id: j['id'] as String,
        code: j['code'] as String,
        description: j['description'] as String?,
        isResolved: (j['is_resolved'] as bool?) ?? false,
        source: j['source'] as String? ?? 'obd',
      );
}

class ObdPartRecommendation {
  final String code;
  final String partName;
  final String partCategory;
  final double fitmentConfidence;
  final String reason;
  final String cartDeepLink;
  final Map<String, dynamic> vehicle;

  const ObdPartRecommendation({
    required this.code,
    required this.partName,
    required this.partCategory,
    required this.fitmentConfidence,
    required this.reason,
    required this.cartDeepLink,
    this.vehicle = const {},
  });

  factory ObdPartRecommendation.fromJson(Map<String, dynamic> j) =>
      ObdPartRecommendation(
        code: j['code'] as String? ?? '',
        partName: j['part_name'] as String? ?? '',
        partCategory: j['part_category'] as String? ?? '',
        fitmentConfidence: (j['fitment_confidence'] as num?)?.toDouble() ?? 0,
        reason: j['reason'] as String? ?? '',
        cartDeepLink: j['cart_deep_link'] as String? ?? '',
        vehicle: (j['vehicle'] as Map?)?.cast<String, dynamic>() ?? const {},
      );
}
