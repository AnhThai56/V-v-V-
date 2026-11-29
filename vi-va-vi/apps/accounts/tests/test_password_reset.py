"""Quên mật khẩu qua email: luồng đầy đủ, không lộ email nào có tài khoản, tài khoản dùng thử không nhận thư, giới hạn số thư mỗi giờ."""
import re

from django.contrib.auth import get_user_model
from django.core import mail
from django.core.cache import cache
from django.test import Client, TestCase

User = get_user_model()
OLD = 'Matkhau-Rat-Dai-91'
NEW = 'Mat-Khau-Moi-Rat-Dai-77'


class PasswordReset(TestCase):
    def setUp(self):
        cache.clear()
        self.user = User.objects.create_user('lan', 'lan@example.com', OLD)

    def link_from_mail(self):
        return re.search(r'http://testserver(/dat-lai-mat-khau/\S+)', mail.outbox[-1].body).group(1)

    def test_login_page_links_to_reset(self):
        self.assertContains(self.client.get('/dang-nhap/'), '/quen-mat-khau/')

    def test_full_flow_changes_the_password_and_the_link_works_once(self):
        r = self.client.post('/quen-mat-khau/', {'email': 'Lan@Example.com'})            # không phân biệt hoa thường
        self.assertRedirects(r, '/quen-mat-khau/da-gui/')
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, ['lan@example.com'])
        self.assertIn('Đặt lại mật khẩu', mail.outbox[0].subject)
        link = self.link_from_mail()
        step = self.client.get(link, follow=True)                                       # Django đổi token sang địa chỉ set-password trong phiên
        self.assertContains(step, 'Đặt mật khẩu mới')
        done = self.client.post(step.redirect_chain[-1][0], {'new_password1': NEW, 'new_password2': NEW})
        self.assertRedirects(done, '/dat-lai-mat-khau/xong/')
        self.assertTrue(Client().login(username='lan', password=NEW))
        self.assertFalse(Client().login(username='lan', password=OLD))
        again = Client().get(link, follow=True)                                         # dùng lại liên kết cũ
        self.assertContains(again, 'không còn dùng được')

    def test_weak_new_password_is_rejected(self):
        self.client.post('/quen-mat-khau/', {'email': 'lan@example.com'})
        step = self.client.get(self.link_from_mail(), follow=True)
        r = self.client.post(step.redirect_chain[-1][0], {'new_password1': '12345678', 'new_password2': '12345678'})
        self.assertEqual(r.status_code, 200)                                            # ở lại trang, báo lỗi
        self.assertTrue(Client().login(username='lan', password=OLD))

    def test_unknown_email_looks_the_same_and_sends_nothing(self):
        r = self.client.post('/quen-mat-khau/', {'email': 'ai-do@example.com'})
        self.assertRedirects(r, '/quen-mat-khau/da-gui/')
        self.assertEqual(mail.outbox, [])

    def test_demo_accounts_without_password_get_no_mail(self):
        User.objects.create_user('demo_x', 'demo@example.com')                          # không mật khẩu, giống tài khoản dùng thử
        self.client.post('/quen-mat-khau/', {'email': 'demo@example.com'})
        self.assertEqual(mail.outbox, [])

    def test_each_email_gets_at_most_three_mails_per_hour(self):
        for _ in range(5):
            r = self.client.post('/quen-mat-khau/', {'email': 'lan@example.com'})
            self.assertRedirects(r, '/quen-mat-khau/da-gui/')                           # vượt giới hạn vẫn trả trang "đã gửi"
        self.assertEqual(len(mail.outbox), 3)
        User.objects.create_user('minh', 'khac@example.com', OLD)                       # email khác có bộ đếm riêng, không bị ảnh hưởng
        self.client.post('/quen-mat-khau/', {'email': 'khac@example.com'})
        self.assertEqual(len(mail.outbox), 3 + 1)
