from django import forms
from django.contrib.auth import get_user_model
from django.contrib.auth.forms import UserCreationForm

User = get_user_model()


class SignupForm(UserCreationForm):
    email = forms.EmailField(label='Email', required=True)
    district = forms.CharField(label='Khu vực (quận/huyện)', max_length=80, required=False,
                               help_text='Dùng để gợi ý người ở gần trong cộng đồng. Có thể bỏ trống.')

    class Meta:
        model = User
        fields = ('username', 'email')

    def clean_email(self):
        email = self.cleaned_data['email'].strip().lower()
        if User.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError('Email này đã có tài khoản.')
        return email

    def save(self, commit=True):
        user = super().save(commit=False)
        user.email = self.cleaned_data['email']
        if commit:
            user.save()
            user.profile.district = self.cleaned_data.get('district', '')
            user.profile.save(update_fields=['district'])
        return user
