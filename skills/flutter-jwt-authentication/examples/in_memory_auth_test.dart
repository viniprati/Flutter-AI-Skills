import 'dart:async';

import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';

import 'in_memory_auth.dart';

void main() {
  const loginBody =
      '{"tokenType":"Bearer","accessToken":"test-token","expiresIn":3600}';

  InMemoryAuth buildAuth(MockClientHandler handler, {Uri? baseUri}) {
    final client = MockClient(handler);
    addTearDown(client.close);
    return InMemoryAuth(
      client: client,
      baseUri: baseUri ?? Uri.parse('https://api.example.test/'),
    );
  }

  Matcher failsWith(AuthFailureKind kind) => throwsA(
    isA<AuthFailure>().having((failure) => failure.kind, 'kind', kind),
  );

  test('rejeita credencial na URL sem exibi-la no erro', () {
    expect(
      () => buildAuth(
        (_) async => http.Response('', 200),
        baseUri: Uri.parse('https://user:valor-privado@api.example.test/'),
      ),
      throwsA(
        isA<ArgumentError>().having(
          (error) => error.toString(),
          'mensagem',
          isNot(contains('valor-privado')),
        ),
      ),
    );
  });

  test(
    'envia Bearer só ao endpoint previsto e limpa a sessão após 401',
    () async {
      final auth = buildAuth((request) async {
        expect(request.followRedirects, isFalse);
        if (request.url.path == '/v1/auth/login') {
          return http.Response(loginBody, 200);
        }
        expect(request.url.path, '/v1/me');
        expect(request.headers['authorization'], 'Bearer test-token');
        return http.Response('', 401);
      });
      await auth.login('test-user', 'test-password');
      expect(auth.isAuthenticated, isTrue);
      await expectLater(auth.readProfile(), failsWith(AuthFailureKind.expired));
      expect(auth.isAuthenticated, isFalse);
    },
  );

  test('403 não é tratado como expiração', () async {
    final auth = buildAuth((request) async {
      if (request.url.path == '/v1/auth/login') {
        return http.Response(loginBody, 200);
      }
      return http.Response('', 403);
    });
    await auth.login('test-user', 'test-password');
    await expectLater(auth.readProfile(), failsWith(AuthFailureKind.forbidden));
    expect(auth.isAuthenticated, isTrue);
  });

  test('logout descarta um login ainda em andamento', () async {
    final response = Completer<http.Response>();
    final auth = buildAuth((_) => response.future);
    final login = auth.login('test-user', 'test-password');
    auth.logout();
    response.complete(http.Response(loginBody, 200));

    await expectLater(login, failsWith(AuthFailureKind.sessionChanged));
    expect(auth.isAuthenticated, isFalse);
  });

  test(
    'consultar o perfil antes do login terminar preserva a tentativa',
    () async {
      final response = Completer<http.Response>();
      final auth = buildAuth((_) => response.future);
      final login = auth.login('test-user', 'test-password');
      await expectLater(auth.readProfile(), failsWith(AuthFailureKind.expired));
      response.complete(http.Response(loginBody, 200));

      await login;
      expect(auth.isAuthenticated, isTrue);
    },
  );

  for (final status in [200, 401]) {
    test(
      'descarta resposta de perfil $status recebida após novo login',
      () async {
        final profile = Completer<http.Response>();
        final auth = buildAuth((request) async {
          if (request.url.path == '/v1/me') return profile.future;
          return http.Response(loginBody, 200);
        });
        await auth.login('first-user', 'test-password');
        final firstProfile = auth.readProfile();
        await auth.login('second-user', 'test-password');
        profile.complete(http.Response('', status));

        await expectLater(
          firstProfile,
          failsWith(AuthFailureKind.sessionChanged),
        );
        expect(auth.isAuthenticated, isTrue);
      },
    );
  }
}
