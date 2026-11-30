import 'package:flutter/widgets.dart';
import 'package:flutter_test/flutter_test.dart';

import 'adaptive_fonts_demo.dart';

class _NonlinearSystemScaler extends TextScaler {
  const _NonlinearSystemScaler();

  @override
  double scale(double fontSize) =>
      fontSize <= 16 ? fontSize * 2 : fontSize + 16;

  @override
  double get textScaleFactor => scale(14) / 14;
}

void main() {
  testWidgets(
    'o diálogo usa a escala escolhida e restaurar preserva a do aparelho',
    (tester) async {
      await tester.pumpWidget(
        MediaQuery(
          data: MediaQueryData.fromView(tester.view)
              .copyWith(textScaler: const _NonlinearSystemScaler()),
          child: const AdaptiveFontsDemo(),
        ),
      );

      for (var step = 0; step < 4; step++) {
        await tester.tap(find.byTooltip('Aumentar letras'));
        await tester.pump();
      }
      expect(find.text('200% do aparelho'), findsOneWidget);

      final open = find.text('Abrir diálogo').hitTestable();
      await tester.scrollUntilVisible(open, 150);
      await tester.pumpAndSettle();
      await tester.tap(open);
      await tester.pumpAndSettle();

      final title = find.text('Detalhes');
      expect(title, findsOneWidget);
      final dialogScale = MediaQuery.textScalerOf(tester.element(title));
      expect(dialogScale.scale(14), 56);
      expect(dialogScale.scale(28), 88);

      await tester.tap(find.text('Fechar'));
      await tester.pumpAndSettle();
      final reset = find
          .byTooltip('Restaurar tamanho do aparelho')
          .hitTestable();
      await tester.scrollUntilVisible(reset, -150);
      await tester.pumpAndSettle();
      await tester.tap(reset);
      await tester.pump();
      final restored = find.text('100% do aparelho');
      final restoredScale = MediaQuery.textScalerOf(tester.element(restored));
      expect(restoredScale.scale(14), 28);
      expect(restoredScale.scale(28), 44);
    },
  );
}
